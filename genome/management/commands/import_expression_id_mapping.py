"""Load a study-ID -> database-gene mapping table for an expression study.

Usage:
  python manage.py import_expression_id_mapping --study GSE243128 --assembly 45 \
      --file orthology/expression_id_mapping/GSE243128/GSE243128_BASFv1.1_to_IWGChap1_mapping.tsv \
      --method "DIAMOND reciprocal best hits ..."
The TSV columns: study_gene_id, mapped_gene_id, tier, percent_identity,
coverage_study_protein, coverage_mapped_protein. Existing rows for the study are replaced.
"""
import csv

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from genome.models import ExpressionIdMapping, Gene


class Command(BaseCommand):
    help = 'Import an expression study ID mapping table'

    def add_arguments(self, parser):
        parser.add_argument('--study', required=True)
        parser.add_argument('--assembly', type=int, required=True)
        parser.add_argument('--file', required=True)
        parser.add_argument('--method', required=True)

    def handle(self, *args, **o):
        genes = dict(Gene.objects.filter(assembly_id=o['assembly']).values_list('gene_id', 'pk'))
        if not genes:
            raise CommandError(f"No genes for assembly {o['assembly']}")
        rows, missing = [], []
        with open(o['file']) as fh:
            for r in csv.DictReader(fh, delimiter='\t'):
                pk = genes.get(r['mapped_gene_id'])
                if pk is None:
                    missing.append(r['mapped_gene_id'])
                    continue
                rows.append(ExpressionIdMapping(
                    study=o['study'], study_gene_id=r['study_gene_id'], gene_id=pk, tier=r['tier'],
                    percent_identity=float(r['percent_identity']),
                    coverage_study=float(r['coverage_study_protein']),
                    coverage_mapped=float(r['coverage_mapped_protein']), method=o['method']))
        if missing:
            raise CommandError(f'{len(missing)} mapped IDs not found in assembly, e.g. {missing[:5]}')
        with transaction.atomic():
            deleted, _ = ExpressionIdMapping.objects.filter(study=o['study']).delete()
            ExpressionIdMapping.objects.bulk_create(rows, batch_size=2000)
        tiers = {t: sum(1 for r in rows if r.tier == t) for t in ('one_to_one', 'partial')}
        self.stdout.write(self.style.SUCCESS(f"{o['study']}: replaced {deleted}, loaded {len(rows)} {tiers}"))
