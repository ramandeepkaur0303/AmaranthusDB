"""Import OrthoFinder results (orthogroups + pairwise orthologs) into the database.

Reads, from an OrthoFinder results directory (files are only read):
  Orthogroups/Orthogroups.tsv                 orthogroup -> genes per species label
  Orthogroups/Orthogroups_UnassignedGenes.tsv genes OrthoFinder left unassigned (single-gene orthogroups)
  Orthologs/<species>.tsv.gz                  pairwise orthologs (gene-tree based)
  WorkingDirectory/SequenceIDs.txt            the original FASTA IDs

OrthoFinder rewrites some characters in its output tables (e.g. A. cruentus "gene:Amacr..." becomes
"gene_Amacr..."). IDs are translated back to the original FASTA IDs using SequenceIDs.txt; a collision
or an ID that is not a database gene stops the import.

Species labels are mapped to database assemblies with the manifest used to build the OrthoFinder input
(orthology/orthofinder/orthofinder_assemblies.tsv: label -> db_assembly_id).

Stored:
  Orthogroup      one row per orthogroup, with gene/assembly/species counts and per-assembly gene counts
  Gene.orthogroup the orthogroup of each gene
  GeneOrtholog    one row per unordered gene pair (gene_a < gene_b), relation 1:1 / 1:many / many:many

  python manage.py import_orthofinder --results DIR --manifest TSV --method "OrthoFinder 3.2 (run 2026-12-02)" --dry-run
  python manage.py import_orthofinder ... [--replace]
"""
import csv
import glob
import gzip
import os
import re
from collections import Counter, defaultdict

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from genome.models import Gene, GeneOrtholog, GenomeAssembly, Orthogroup

SAFE_CHARS = re.compile(r'[^A-Za-z0-9_.\-]')


class Command(BaseCommand):
    help = 'Import OrthoFinder orthogroups and orthologs.'

    def add_arguments(self, parser):
        parser.add_argument('--results', required=True, help='OrthoFinder Results_* directory')
        parser.add_argument('--manifest', required=True, help='TSV with label and db_assembly_id columns')
        parser.add_argument('--method', required=True, help='Label stored with every row')
        parser.add_argument('--replace', action='store_true', help='Delete previously imported OrthoFinder data first')
        parser.add_argument('--dry-run', action='store_true')

    # ------------------------------------------------------------------ helpers
    def _id_translator(self, results):
        path = os.path.join(results, 'WorkingDirectory', 'SequenceIDs.txt')
        originals = [line.split(': ', 1)[1].strip() for line in open(path, encoding='utf-8') if ': ' in line]
        table = {}
        for original in originals:
            written = SAFE_CHARS.sub('_', original)
            if written != original:
                if written in table and table[written] != original:
                    raise CommandError(f'ID collision after OrthoFinder renaming: {written}')
                table[written] = original
        self.stdout.write(f'  {len(originals):,} input IDs; {len(table):,} were rewritten by OrthoFinder and are translated back')
        return lambda gid: table.get(gid, gid)

    # ------------------------------------------------------------------ main
    def handle(self, *args, **o):
        results = o['results']
        for sub in ('Orthogroups/Orthogroups.tsv', 'Orthogroups/Orthogroups_UnassignedGenes.tsv', 'Orthologs',
                    'WorkingDirectory/SequenceIDs.txt'):
            if not os.path.exists(os.path.join(results, sub)):
                raise CommandError(f'Missing {sub} in {results}')

        with open(o['manifest'], encoding='utf-8') as fh:
            rows = list(csv.DictReader((l for l in fh if not l.startswith('#')), delimiter='\t'))
        label_to_asm = {r['label']: int(r['db_assembly_id']) for r in rows}
        assemblies = GenomeAssembly.objects.in_bulk(list(label_to_asm.values()))
        missing_asm = [l for l, a in label_to_asm.items() if a not in assemblies]
        if missing_asm:
            raise CommandError(f'Assemblies not in database: {missing_asm}')
        asm_species = {a: assemblies[a].species_id for a in label_to_asm.values()}

        translate = self._id_translator(results)
        db_gene_asm = dict(Gene.objects.filter(assembly_id__in=list(label_to_asm.values()))
                           .values_list('gene_id', 'assembly_id'))

        # ---- orthogroups (assigned + unassigned)
        og_genes = {}
        og_assigned = {}
        problems = Counter()
        examples = defaultdict(list)
        for fname, assigned in (('Orthogroups.tsv', True), ('Orthogroups_UnassignedGenes.tsv', False)):
            with open(os.path.join(results, 'Orthogroups', fname), encoding='utf-8') as fh:
                reader = csv.reader(fh, delimiter='\t')
                header = next(reader)
                labels = header[1:]
                unknown = [l for l in labels if l not in label_to_asm]
                if unknown:
                    raise CommandError(f'{fname}: species labels not in manifest: {unknown}')
                for row in reader:
                    og = row[0]
                    members = []
                    for label, cell in zip(labels, row[1:]):
                        for gid in (x.strip() for x in cell.split(',')):
                            if not gid:
                                continue
                            gid = translate(gid)
                            asm = label_to_asm[label]
                            if db_gene_asm.get(gid) != asm:
                                problems['gene not in database for its assembly'] += 1
                                if len(examples['gene']) < 5:
                                    examples['gene'].append(f'{label}:{gid}')
                                continue
                            members.append((gid, asm))
                    if og in og_genes:
                        raise CommandError(f'Orthogroup listed twice: {og}')
                    og_genes[og] = members
                    og_assigned[og] = assigned

        gene_og = {}
        for og, members in og_genes.items():
            for gid, _ in members:
                if gid in gene_og:
                    problems['gene in more than one orthogroup'] += 1
                gene_og[gid] = og

        # ---- pairwise orthologs
        pairs = {}
        rel_count = Counter()
        n_rows = 0
        for path in sorted(glob.glob(os.path.join(results, 'Orthologs', '*.tsv.gz'))):
            with gzip.open(path, 'rt', encoding='utf-8') as fh:
                header = next(fh).rstrip('\n').split('\t')
                for line in fh:
                    og, _species_b, genes_a, genes_b = line.rstrip('\n').split('\t')
                    n_rows += 1
                    a_list = [translate(x.strip()) for x in genes_a.split(',') if x.strip()]
                    b_list = [translate(x.strip()) for x in genes_b.split(',') if x.strip()]
                    if len(a_list) == 1 and len(b_list) == 1:
                        relation = 'ortholog_one2one'
                    elif len(a_list) == 1 or len(b_list) == 1:
                        relation = 'ortholog_one2many'
                    else:
                        relation = 'ortholog_many2many'
                    for a in a_list:
                        for b in b_list:
                            if a not in db_gene_asm or b not in db_gene_asm:
                                problems['ortholog gene not in database'] += 1
                                continue
                            key = (a, b) if a < b else (b, a)
                            if key not in pairs:
                                pairs[key] = (relation, og)
                                rel_count[relation] += 1

        # ---- report
        species_n = len(set(asm_species.values()))
        cat = Counter()
        for og, members in og_genes.items():
            n_asm = len({a for _, a in members})
            n_sp = len({asm_species[a] for _, a in members})
            cat[(n_asm, n_sp)] += 1
        self.stdout.write(f'  orthogroups: {sum(og_assigned.values()):,} assigned + '
                          f'{sum(1 for v in og_assigned.values() if not v):,} unassigned single genes')
        self.stdout.write(f'  genes placed: {len(gene_og):,} (assemblies: {len(label_to_asm)}, species: {species_n})')
        self.stdout.write(f'  ortholog table rows read: {n_rows:,}; unique gene pairs: {len(pairs):,} {dict(rel_count)}')
        if problems:
            self.stdout.write(self.style.ERROR(f'  PROBLEMS: {dict(problems)} e.g. {dict(examples)}'))
            raise CommandError('Stopping: fix the problems above before importing.')
        self.stdout.write(self.style.SUCCESS('  all genes match database genes of the right assembly'))

        if o['dry_run']:
            self.stdout.write(self.style.WARNING('  dry run - database not changed'))
            return

        # ---- write
        with transaction.atomic():
            if Orthogroup.objects.exists() or GeneOrtholog.objects.filter(method=o['method']).exists():
                if not o['replace']:
                    raise CommandError('OrthoFinder data already present; use --replace.')
                Gene.objects.filter(orthogroup__isnull=False).update(orthogroup=None)
                GeneOrtholog.objects.filter(method__startswith='OrthoFinder').delete()
                Orthogroup.objects.all().delete()

            ogs = []
            for og, members in og_genes.items():
                counts = Counter(a for _, a in members)
                ogs.append(Orthogroup(
                    og_id=og, n_genes=len(members), n_assemblies=len(counts),
                    n_species=len({asm_species[a] for a in counts}),
                    gene_counts={str(a): n for a, n in sorted(counts.items())},
                    assigned=og_assigned[og], method=o['method']))
            Orthogroup.objects.bulk_create(ogs, batch_size=5000)
            self.stdout.write(f'  wrote {len(ogs):,} orthogroups')

            by_og = defaultdict(list)
            for gid, og in gene_og.items():
                by_og[og].append(gid)
            done = 0
            for og, gids in by_og.items():
                for i in range(0, len(gids), 900):
                    Gene.objects.filter(gene_id__in=gids[i:i + 900]).update(orthogroup_id=og)
                done += len(gids)
            self.stdout.write(f'  linked {done:,} genes to their orthogroup')

            batch = []
            written = 0
            for (a, b), (relation, og) in pairs.items():
                batch.append(GeneOrtholog(gene_a_id=a, gene_b_id=b, relation=relation, orthogroup=og,
                                          method=o['method']))
                if len(batch) >= 20000:
                    GeneOrtholog.objects.bulk_create(batch, batch_size=20000)
                    written += len(batch)
                    batch = []
            if batch:
                GeneOrtholog.objects.bulk_create(batch, batch_size=20000)
                written += len(batch)
            self.stdout.write(self.style.SUCCESS(f'  wrote {written:,} ortholog pairs'))
