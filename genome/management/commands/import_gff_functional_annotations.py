"""Import functional cross-references already embedded in a GFF3 file.

This command deliberately imports only explicit, machine-readable identifiers:
GO, KEGG, InterPro, Pfam, EC, and NCBI protein accessions.  Free-text GFF3
notes are not converted into ontology annotations.
"""

import gzip
import re
from collections import defaultdict
from urllib.parse import unquote

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from genome.models import FunctionalAnnotation, Gene, GenomeAssembly


ATTR_RE = re.compile(r'([^=;]+)=([^;]*)')
GO_RE = re.compile(r'GO:\d{7}')
KEGG_RE = re.compile(r'(?:K\d{5}|ko\d{5}|map\d{5})')
IPR_RE = re.compile(r'IPR\d{6}')
PFAM_RE = re.compile(r'PF\d{5}')
EC_RE = re.compile(r'(?:EC:)?\d+\.\d+\.\d+\.(?:\d+|-)')


def parse_attributes(value):
    return {key: unquote(val) for key, val in ATTR_RE.findall(value)}


def add_identifier(rows, gene_id, source, accession, description=''):
    if accession:
        rows[(gene_id, source, accession)] = description


class Command(BaseCommand):
    help = 'Import explicit GO/KEGG/InterPro/Pfam/EC/NCBI identifiers from a GFF3 file.'

    def add_arguments(self, parser):
        parser.add_argument('--assembly-id', type=int, required=True,
                            help='Existing GenomeAssembly primary key.')
        parser.add_argument('--gff3', required=True,
                            help='Source GFF3 file (.gff, .gff3, optionally gzipped).')
        parser.add_argument('--dry-run', action='store_true',
                            help='Report compatible rows without writing them.')

    def handle(self, *args, **options):
        try:
            assembly = GenomeAssembly.objects.get(pk=options['assembly_id'])
        except GenomeAssembly.DoesNotExist as exc:
            raise CommandError(f'Assembly id={options["assembly_id"]} does not exist.') from exc

        path = options['gff3']
        opener = gzip.open if path.endswith('.gz') else open
        gene_rows = {}
        transcript_to_gene = {}
        cds_rows = []

        self.stdout.write(f'Assembly: {assembly.full_display_name}')
        self.stdout.write(f'GFF3: {path}')
        with opener(path, 'rt', encoding='utf-8') as handle:
            for line in handle:
                if not line or line.startswith('#'):
                    continue
                fields = line.rstrip('\r\n').split('\t')
                if len(fields) != 9:
                    continue
                feature_type, attrs = fields[2], parse_attributes(fields[8])
                feature_id = attrs.get('ID', '')
                if feature_type in {'gene', 'pseudogene'}:
                    gene_id = feature_id.removeprefix('gene-')
                    if gene_id:
                        gene_rows[feature_id] = (gene_id, attrs)
                elif feature_type in {'mRNA', 'transcript'}:
                    if feature_id and attrs.get('Parent'):
                        transcript_to_gene[feature_id] = attrs['Parent'].split(',')[0]
                elif feature_type == 'CDS' and attrs.get('Parent'):
                    cds_rows.append((attrs['Parent'].split(',')[0], attrs))

        rows = {}
        for _raw_id, (gene_id, attrs) in gene_rows.items():
            description = attrs.get('description', attrs.get('product', ''))
            searchable = ' '.join(attrs.values())
            for accession in GO_RE.findall(searchable):
                add_identifier(rows, gene_id, 'GO', accession, description)
            for accession in KEGG_RE.findall(searchable):
                add_identifier(rows, gene_id, 'KEGG', accession, description)
            for accession in IPR_RE.findall(searchable):
                add_identifier(rows, gene_id, 'InterPro', accession, description)
            for accession in PFAM_RE.findall(searchable):
                add_identifier(rows, gene_id, 'Pfam', accession, description)
            for accession in EC_RE.findall(searchable):
                accession = accession if accession.startswith('EC:') else f'EC:{accession}'
                add_identifier(rows, gene_id, 'EC', accession, description)

            for dbxref in attrs.get('Dbxref', '').split(','):
                if dbxref.startswith('NCBI_GP:'):
                    add_identifier(rows, gene_id, 'NCBI', dbxref.split(':', 1)[1], description)

        for transcript_id, attrs in cds_rows:
            parent_raw = transcript_to_gene.get(transcript_id, '')
            gene = gene_rows.get(parent_raw)
            if not gene:
                continue
            gene_id = gene[0]
            protein_id = attrs.get('protein_id', '')
            dbxref = attrs.get('Dbxref', '')
            for item in dbxref.split(','):
                if item.startswith('NCBI_GP:'):
                    protein_id = item.split(':', 1)[1]
                    break
            product = attrs.get('product', '')
            add_identifier(rows, gene_id, 'NCBI', protein_id,
                           '' if product == protein_id else product)

        available_gene_ids = set(Gene.objects.filter(assembly=assembly).values_list('gene_id', flat=True))
        compatible = [
            FunctionalAnnotation(gene_id=gene_id, source=source,
                                 accession=accession, description=description[:5000])
            for (gene_id, source, accession), description in rows.items()
            if gene_id in available_gene_ids
        ]
        unmatched = len(rows) - len(compatible)
        counts = defaultdict(int)
        for item in compatible:
            counts[item.source] += 1

        self.stdout.write(f'GFF3 genes: {len(gene_rows):,}')
        self.stdout.write(f'Explicit identifier rows: {len(rows):,}')
        self.stdout.write(f'Matching database rows: {len(compatible):,}')
        if unmatched:
            self.stdout.write(self.style.WARNING(
                f'Skipped {unmatched:,} rows because their gene IDs are not present in this assembly.'))
        self.stdout.write('By source: ' + (', '.join(f'{key}={value:,}' for key, value in sorted(counts.items())) or 'none'))

        if options['dry_run']:
            self.stdout.write(self.style.WARNING('Dry run - nothing written.'))
            return

        with transaction.atomic():
            FunctionalAnnotation.objects.bulk_create(compatible, batch_size=5000, ignore_conflicts=True)
        total = FunctionalAnnotation.objects.filter(gene__assembly=assembly).count()
        self.stdout.write(self.style.SUCCESS(
            f'Functional annotations for this assembly: {total:,}'))
