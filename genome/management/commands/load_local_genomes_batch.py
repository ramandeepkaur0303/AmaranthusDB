"""
Batch wrapper for load_local_genome using a TSV/CSV manifest.

Required columns:
  directory
  species_name

Optional columns:
  common_name
  assembly_name
  accession
  assembly_level
  taxonomy_id
  fasta
  gff3
  fasta_only
  id_suffix   (e.g. _hap2; required when haplotypes share gene IDs)
  replace     (true to wipe and reload an assembly's genes)

Example TSV:
directory	species_name	assembly_name	accession	assembly_level	fasta	gff3
/data/Apal_hap1	Amaranthus palmeri	Apal_hap1_lab	APAL_LAB_001	chromosome	assembly.fa	genes.gff3
"""

import csv
import os

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError


TRUTHY = {'1', 'true', 'yes', 'y'}


class Command(BaseCommand):
    help = 'Batch load local genome assemblies from a TSV/CSV manifest.'

    def add_arguments(self, parser):
        parser.add_argument('manifest', help='Path to TSV or CSV manifest.')
        parser.add_argument('--delimiter', default='',
                            help='Override delimiter. Default: auto-detect from extension (.tsv/.csv).')
        parser.add_argument('--dry-run', action='store_true',
                            help='Pass through to load_local_genome without writing.')
        parser.add_argument('--batch-size', type=int, default=5000)

    def handle(self, *args, **options):
        manifest = os.path.abspath(options['manifest'])
        if not os.path.isfile(manifest):
            raise CommandError(f'Manifest not found: {manifest}')

        delimiter = options['delimiter']
        if not delimiter:
            delimiter = '\t' if manifest.endswith('.tsv') else ','

        with open(manifest, newline='', encoding='utf-8') as fh:
            reader = csv.DictReader(fh, delimiter=delimiter)
            rows = list(reader)

        if not rows:
            raise CommandError('Manifest is empty.')

        required = {'directory', 'species_name'}
        missing = [name for name in required if name not in reader.fieldnames]
        if missing:
            raise CommandError(f'Manifest missing required columns: {", ".join(missing)}')

        loaded = 0
        for idx, row in enumerate(rows, start=2):
            directory = (row.get('directory') or '').strip()
            species_name = (row.get('species_name') or '').strip()
            if not directory or not species_name:
                raise CommandError(f'Row {idx}: directory and species_name are required.')

            kwargs = {
                'species_name': species_name,
                'common_name': (row.get('common_name') or '').strip(),
                'assembly_name': (row.get('assembly_name') or '').strip(),
                'accession': (row.get('accession') or '').strip(),
                'assembly_level': (row.get('assembly_level') or 'chromosome').strip() or 'chromosome',
                'taxonomy_id': (row.get('taxonomy_id') or '').strip(),
                'fasta': (row.get('fasta') or '').strip(),
                'gff3': (row.get('gff3') or '').strip(),
                'batch_size': options['batch_size'],
                'dry_run': options['dry_run'],
                'fasta_only': (row.get('fasta_only') or '').strip().lower() in TRUTHY,
                'replace': (row.get('replace') or '').strip().lower() in TRUTHY,
            }
            if (row.get('id_suffix') or '').strip():
                kwargs['id_suffix'] = row['id_suffix'].strip()

            self.stdout.write(self.style.NOTICE(
                f'[{loaded + 1}/{len(rows)}] Loading {species_name} from {directory}'
            ))
            call_command('load_local_genome', directory, **kwargs)
            loaded += 1

        self.stdout.write(self.style.SUCCESS(
            f'Batch complete. Processed {loaded} assemblies from {manifest}'
        ))
