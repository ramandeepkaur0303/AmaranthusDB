"""Load AmaranthQTLdb studies.csv (publication details for QTL records) verbatim; replaces existing rows.

Usage: python manage.py import_amaranthqtldb_studies --source PATH/TO/data/curated/studies.csv
"""
import csv

from django.core.management.base import BaseCommand
from django.db import transaction

from genome.models import QTLStudy

FIELDS = ['year', 'authors', 'title', 'journal', 'doi', 'pmcid', 'species', 'design', 'reference_genome']


class Command(BaseCommand):
    help = 'Import AmaranthQTLdb study (publication) records'

    def add_arguments(self, parser):
        parser.add_argument('--source', required=True)

    def handle(self, *args, **o):
        with open(o['source'], encoding='utf-8-sig', newline='') as fh:
            rows = [QTLStudy(study_id=r['study_id'].strip(), **{f: (r.get(f) or '').strip() for f in FIELDS})
                    for r in csv.DictReader(fh) if r.get('study_id', '').strip()]
        with transaction.atomic():
            QTLStudy.objects.all().delete()
            QTLStudy.objects.bulk_create(rows)
        self.stdout.write(self.style.SUCCESS(f'{len(rows)} studies loaded'))
