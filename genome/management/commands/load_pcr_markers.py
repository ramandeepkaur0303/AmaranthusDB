"""
Management command: load_pcr_markers
Loads named PCR primer data from the 'Named Primers' sheet of
Amaranthus_Molecular_PCR_Markers_Complete.xlsx into the PCRMarker model.

Usage:
    python manage.py load_pcr_markers --excel <path_to_xlsx> [--clear]
"""
import os
from django.core.management.base import BaseCommand, CommandError
from genome.models import PCRMarker


def _str(val):
    if val is None:
        return ''
    return str(val).strip()


class Command(BaseCommand):
    help = 'Load PCR marker primer data from Excel into PCRMarker model'

    def add_arguments(self, parser):
        parser.add_argument('--excel', default=None, help='Path to Excel file')
        parser.add_argument('--clear', action='store_true', help='Clear existing PCRMarker rows first')

    def handle(self, *args, **options):
        try:
            import openpyxl
        except ImportError:
            raise CommandError('openpyxl is required: pip install openpyxl')

        excel_path = options['excel'] or os.path.join(
            os.path.dirname(__file__),
            '..', '..', '..', '..',
            'AmaranthDB', 'Amaranthus_Molecular_PCR_Markers_Complete.xlsx'
        )
        excel_path = os.path.normpath(excel_path)
        if not os.path.exists(excel_path):
            raise CommandError(f'Excel file not found: {excel_path}')

        if options['clear']:
            deleted, _ = PCRMarker.objects.all().delete()
            self.stdout.write(f'Cleared {deleted} existing PCRMarker records.')

        wb = openpyxl.load_workbook(excel_path, read_only=True, data_only=True)
        sheet_name = 'Named Primers'
        if sheet_name not in wb.sheetnames:
            raise CommandError(f"Sheet '{sheet_name}' not found. Available: {wb.sheetnames}")

        ws = wb[sheet_name]
        rows = list(ws.iter_rows(values_only=True))

        # Find header row
        header_idx = None
        for i, row in enumerate(rows):
            if row and any(_str(c) in ('Primer Name', 'Primer Name / Code', 'Marker System') for c in row):
                header_idx = i
                break

        if header_idx is None:
            raise CommandError('Could not locate header row in sheet.')

        headers = [_str(c).lower() for c in rows[header_idx]]

        def col(row, *keys):
            for k in keys:
                for i, h in enumerate(headers):
                    if k.lower() in h and i < len(row):
                        v = _str(row[i])
                        if v:
                            return v
            return ''

        created = 0
        skipped = 0
        current_type = ''

        for row in rows[header_idx + 1:]:
            if not any(row):
                continue
            first = _str(row[0])
            if first.upper().startswith('SECTION') or (first and all(c is None for c in row[1:])):
                continue

            mtype_cell = col(row, 'type', 'marker type')
            if mtype_cell:
                current_type = mtype_cell
            mtype = current_type or mtype_cell

            name = col(row, 'primer name')
            if not name:
                skipped += 1
                continue

            seq_fwd = col(row, "sequence (5'", "5'→3'", 'sequence')
            seq_rev = col(row, 'reverse primer', "reverse primer (5'", 'reverse')
            if seq_rev in ('—', '-', 'N/A', 'n/a'):
                seq_rev = ''

            PCRMarker.objects.update_or_create(
                marker_name=name,
                marker_type=mtype,
                defaults={
                    'sequence_fwd':    seq_fwd,
                    'sequence_rev':    seq_rev,
                    'annealing_temp':  col(row, 'annealing', 'temp'),
                    'band_size_range': col(row, 'band', 'size range', 'allele size'),
                    'pic_polymorphism':col(row, 'pic', 'polymorphism'),
                    'study_country':   col(row, 'country', 'study country'),
                    'key_finding':     col(row, 'key finding', 'finding'),
                    'reference':       col(row, 'reference'),
                }
            )
            created += 1

        self.stdout.write(self.style.SUCCESS(
            f'Done. Loaded {created} PCRMarker records ({skipped} rows skipped).'
        ))
