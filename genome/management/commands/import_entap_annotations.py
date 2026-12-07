"""Import EnTAP functional annotation embedded in a GFF3 (gene lines) into the database.

Expected gene-line attributes (Raiyemo et al. assemblies, EnTAP v2.3.0 merged into the final GFF3):
    ID=...;Name=...;Dbxref=<best hit accession>;Ontology_term=GO:...,GO:...;
    Note=<best hit description> [<hit species>]:(InterPro|IPR000000|<domain description>)
Note is the last attribute and may itself contain ";" (UniProt "RecName: ...; AltName: ..."), so
attributes are split only before a known key.

What is stored, without rewording the source text:
    Gene.description        Note text before ":(InterPro|..." (the best-hit description and species)
    FunctionalAnnotation    GO        one row per GO term in Ontology_term
                            InterPro  the IPR accession + domain description from Note
                            NCBI / SwissProt the Dbxref best-hit accession + best-hit description
Gene IDs are mapped with the assembly's feature_id_suffix (e.g. AMAAK/AMASP "_hap1").

    python manage.py import_entap_annotations --assembly-id 36 --gff3 PATH --export-tsv OUT.tsv --dry-run
    python manage.py import_entap_annotations --assembly-id 36 --gff3 PATH --replace
"""
import csv
import re
from collections import Counter
from urllib.parse import unquote

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from genome.models import FunctionalAnnotation, Gene, GenomeAssembly

KNOWN_KEYS = ('ID', 'Name', 'Dbxref', 'Ontology_term', 'Note', 'Parent', 'isotype', 'anticodon',
              'gene_biotype', 'Alias', 'Target', 'Gap', 'Derives_from', 'Is_circular', 'sid', 'origin')
KEY_SPLIT_RE = re.compile(r';(?=(?:%s)=)' % '|'.join(KNOWN_KEYS))
# Trailing domain in Note, e.g. ":(InterPro|IPR001613|Flavin amine oxidase)" or ":(PANTHER|PTHR10742|...)"
DOMAIN_RE = re.compile(r':\(([A-Za-z0-9_-]+)\|([^|)]*)\|(.*)\)\s*$')
# IWGC/MAKER best-hit Dbxref "<hit accession>:<gene/feature id>:<score>", e.g.
# "XP_021721728.1:110689287:167.0" (NCBI protein : GeneID) or "AA049522-RA:cogeFid2210260062:64.0" (CoGe feature)
MAKER_HIT_RE = re.compile(r'^([^:]+):[^:]+:[\d.]+$')
GO_RE = re.compile(r'^GO:\d{7}$')
UNIPROT_RE = re.compile(r'^(?:[OPQ][0-9][A-Z0-9]{3}[0-9]|[A-NR-Z][0-9](?:[A-Z][A-Z0-9]{2}[0-9]){1,2})(?:\.\d+)?$')


def parse_attributes(text):
    """Split GFF3 attributes; values are URL-decoded (GFF3 escapes ',' ';' '=' as %2C %3B %3D)."""
    attrs = {}
    for part in KEY_SPLIT_RE.split(text.strip().rstrip(';')):
        if '=' in part:
            key, value = part.split('=', 1)
            attrs[key.strip()] = unquote(value.strip())
    return attrs


def parse_note(note):
    """Split a Note into (best-hit description, domain database, domain accession, domain description).

    The domain database is kept as written (InterPro, PANTHER, MobiDBLite, ...); "Unknown" entries are dropped.
    """
    m = DOMAIN_RE.search(note)
    if not m:
        return note.strip(), '', '', ''
    db, acc, desc = m.group(1).strip(), m.group(2).strip(), m.group(3).strip()
    if acc.lower() == 'unknown' or not acc:
        db, acc, desc = '', '', ''
    return note[:m.start()].strip(), db, acc, desc


def hit_source(accession):
    """Return (source, accession) for an EnTAP best-hit Dbxref.

    RefSeq (XP_/NP_...) and GenBank (KMT18287.1, QIA97905.1) proteins -> NCBI;
    Swiss-Prot ("sp|Q86HG0|GMPPA_DICDI" or a bare UniProt accession) -> SwissProt (accession only).
    """
    m = MAKER_HIT_RE.match(accession)
    if m:
        accession = m.group(1)
    if accession.startswith(('sp|', 'tr|')):
        parts = accession.split('|')
        return 'SwissProt', parts[1] if len(parts) > 1 else accession
    if re.match(r'^[XNWY]P_\d+', accession) or re.match(r'^[A-Z]{3}\d{5,7}\.\d+$', accession):
        return 'NCBI', accession
    if UNIPROT_RE.match(accession):
        return 'SwissProt', accession
    if re.match(r'^\d[A-Z0-9]{3}_[A-Za-z0-9]+$', accession):
        return 'PDB', accession
    return 'other', accession


class Command(BaseCommand):
    help = 'Import EnTAP functional annotation from GFF3 gene attributes (Note/Dbxref/Ontology_term).'

    def add_arguments(self, parser):
        parser.add_argument('--assembly-id', type=int, required=True)
        parser.add_argument('--gff3', required=True)
        parser.add_argument('--export-tsv', default='', help='Also write the parsed annotation table here.')
        parser.add_argument('--replace', action='store_true',
                            help='Delete existing functional annotation rows for this assembly and '
                                 'overwrite gene descriptions with the EnTAP text.')
        parser.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **opts):
        try:
            assembly = GenomeAssembly.objects.get(pk=opts['assembly_id'])
        except GenomeAssembly.DoesNotExist as exc:
            raise CommandError(f'Assembly id={opts["assembly_id"]} does not exist.') from exc

        db_genes = set(Gene.objects.filter(assembly=assembly).values_list('gene_id', flat=True))
        records, missing, stats = [], [], Counter()
        with open(opts['gff3'], encoding='utf-8') as fh:
            for line in fh:
                if line.startswith('#'):
                    continue
                f = line.rstrip('\r\n').split('\t')
                if len(f) != 9 or f[2] != 'gene':
                    continue
                stats['gene lines'] += 1
                a = parse_attributes(f[8])
                if a.get('gene_biotype') and not (a.get('Note') or a.get('Dbxref')):
                    stats['non-coding genes (no EnTAP fields)'] += 1
                    continue
                source_id = a.get('ID', '')
                gene_id = assembly.namespaced_feature_id(source_id)
                if gene_id not in db_genes:
                    missing.append(source_id)
                    continue
                desc, dom_db, dom_acc, dom_desc = parse_note(a.get('Note', ''))
                gos = [g.strip() for g in a.get('Ontology_term', '').split(',') if GO_RE.match(g.strip())]
                hits = [h.strip() for h in a.get('Dbxref', '').split(',') if h.strip()]
                records.append({'source_gene_id': source_id, 'gene_id': gene_id, 'description': desc,
                                'best_hit': ','.join(hits), 'go_terms': ','.join(gos),
                                'domain_db': dom_db, 'domain_accession': dom_acc,
                                'domain_description': dom_desc})
                stats['with description'] += bool(desc)
                stats['with GO'] += bool(gos)
                stats['with domain'] += bool(dom_acc)
                stats['with best hit'] += bool(hits)

        rows = {}
        for r in records:
            for go in r['go_terms'].split(',') if r['go_terms'] else []:
                rows[(r['gene_id'], 'GO', go)] = ''
            if r['domain_accession']:
                rows[(r['gene_id'], r['domain_db'], r['domain_accession'])] = r['domain_description']
            for hit in r['best_hit'].split(',') if r['best_hit'] else []:
                source, accession = hit_source(hit)
                rows[(r['gene_id'], source, accession)] = r['description']
        by_source = Counter(source for _, source, _ in rows)

        self.stdout.write(f'Assembly [{assembly.pk}] {assembly.full_display_name} <- {opts["gff3"]}')
        self.stdout.write('  ' + ', '.join(f'{k}: {v:,}' for k, v in stats.items()))
        self.stdout.write(f'  annotation rows: {len(rows):,} (' + ', '.join(f'{k}={v:,}' for k, v in sorted(by_source.items())) + ')')
        if missing:
            self.stdout.write(self.style.WARNING(f'  {len(missing)} GFF genes not in the database, e.g. {missing[:3]}'))

        if opts['export_tsv']:
            with open(opts['export_tsv'], 'w', newline='', encoding='utf-8') as out:
                w = csv.DictWriter(out, fieldnames=list(records[0]) if records else [], delimiter='\t')
                w.writeheader()
                w.writerows(records)
            self.stdout.write(f'  exported {len(records):,} genes -> {opts["export_tsv"]}')

        if opts['dry_run']:
            self.stdout.write(self.style.WARNING('  dry run - database not changed'))
            return

        with transaction.atomic():
            existing = FunctionalAnnotation.objects.filter(gene__assembly=assembly)
            if existing.exists():
                if not opts['replace']:
                    raise CommandError(f'{existing.count():,} annotation rows already exist for this assembly; '
                                       'use --replace to reload.')
                existing.delete()
            FunctionalAnnotation.objects.bulk_create(
                [FunctionalAnnotation(gene_id=g, source=s, accession=acc[:200], description=d[:5000])
                 for (g, s, acc), d in rows.items()], batch_size=5000)
            genes = Gene.objects.in_bulk([r['gene_id'] for r in records if r['description']])
            updated = []
            for r in records:
                gene = genes.get(r['gene_id'])
                if gene and (opts['replace'] or not gene.description):
                    gene.description = r['description'][:5000]
                    updated.append(gene)
            Gene.objects.bulk_update(updated, ['description'], batch_size=2000)
        self.stdout.write(self.style.SUCCESS(f'  wrote {len(rows):,} annotation rows; set {len(updated):,} gene descriptions'))
