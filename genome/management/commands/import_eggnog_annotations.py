"""Import GO, KEGG, Pfam, EC and eggNOG annotations from eggNOG-mapper output."""

import csv
from collections import defaultdict

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from genome.models import FunctionalAnnotation, Gene, GenomeAssembly, Transcript


def values(row, *names):
    """Return comma-separated values from the first present eggNOG column."""
    for name in names:
        value = row.get(name, '')
        if value and value != '-':
            return [item.strip() for item in value.split(',') if item.strip() and item.strip() != '-']
    return []


class Command(BaseCommand):
    help = 'Import functional identifiers from an eggNOG-mapper .emapper.annotations file.'

    def add_arguments(self, parser):
        parser.add_argument('--assembly-id', type=int, required=True)
        parser.add_argument('--annotations', required=True,
                            help='eggNOG-mapper .emapper.annotations output file.')
        parser.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **options):
        try:
            assembly = GenomeAssembly.objects.get(pk=options['assembly_id'])
        except GenomeAssembly.DoesNotExist as exc:
            raise CommandError(f'Assembly id={options["assembly_id"]} does not exist.') from exc

        genes = set(Gene.objects.filter(assembly=assembly).values_list('gene_id', flat=True))
        transcripts = dict(
            Transcript.objects.filter(gene__assembly=assembly).values_list('transcript_id', 'gene_id')
        )
        if not genes:
            raise CommandError(f'{assembly.full_display_name} has no loaded genes.')

        rows = {}
        seen_queries = 0
        matched_queries = 0
        with open(options['annotations'], encoding='utf-8', newline='') as handle:
            header = None
            for line in handle:
                if line.startswith('##') or not line.strip():
                    continue
                if line.startswith('#'):
                    header = [field.lstrip('#').strip() for field in line.rstrip('\n').split('\t')]
                    continue
                if header is None:
                    raise CommandError('The annotation file has no eggNOG-mapper header.')
                data = line.rstrip('\n').split('\t')
                row = dict(zip(header, data))
                query = row.get('query') or row.get('query_name') or row.get('#query') or ''
                # eggNOG queries use the IDs from the source protein FASTA; map them to stored IDs.
                query = assembly.namespaced_feature_id(query.split()[0])
                seen_queries += 1
                gene_id = query if query in genes else transcripts.get(query, '')
                if not gene_id:
                    continue
                matched_queries += 1
                description = row.get('Description', '')
                for accession in values(row, 'GOs'):
                    rows[(gene_id, 'GO', accession)] = description
                for accession in values(row, 'KEGG_ko', 'KEGG_KO'):
                    rows[(gene_id, 'KEGG', accession)] = description
                for accession in values(row, 'KEGG_Pathway'):
                    rows[(gene_id, 'KEGG', accession)] = description
                for accession in values(row, 'PFAMs', 'Pfam'):
                    rows[(gene_id, 'Pfam', accession)] = description
                for accession in values(row, 'EC'):
                    rows[(gene_id, 'EC', f'EC:{accession}' if not accession.startswith('EC:') else accession)] = description
                for accession in values(row, 'eggNOG_OGs'):
                    rows[(gene_id, 'other', accession)] = description

        annotations = [
            FunctionalAnnotation(gene_id=gene_id, source=source, accession=accession,
                                 description=description[:5000])
            for (gene_id, source, accession), description in rows.items()
        ]
        source_counts = defaultdict(int)
        for annotation in annotations:
            source_counts[annotation.source] += 1
        self.stdout.write(f'Assembly: {assembly.full_display_name}')
        self.stdout.write(f'Queries: {seen_queries:,}; mapped to database genes: {matched_queries:,}')
        self.stdout.write('Rows: ' + ', '.join(
            f'{source}={count:,}' for source, count in sorted(source_counts.items())) if annotations else 'Rows: none')
        if options['dry_run']:
            self.stdout.write(self.style.WARNING('Dry run - nothing written.'))
            return
        with transaction.atomic():
            FunctionalAnnotation.objects.bulk_create(annotations, batch_size=5000, ignore_conflicts=True)
        total = FunctionalAnnotation.objects.filter(gene__assembly=assembly).count()
        self.stdout.write(self.style.SUCCESS(f'Functional annotations for this assembly: {total:,}'))
