"""Load exons that a published GFF3 attaches directly to a gene (no mRNA/transcript in between).

NCBI RefSeq annotates pseudogenes this way:  pseudogene -> exon.  The genome loaders only store
exons under transcripts, so these were skipped. This command stores them exactly as published,
linked to the gene (Exon.gene) with no transcript. Only genes of the given assembly that have no
transcript in the database are touched; existing rows for those genes are replaced.

Usage:
  python manage.py import_gene_direct_exons --assembly 6 \
      --gff data/annotations/finalized/Atricolor_RefSeq/Atricolor_RefSeq.gff3
"""
import re
from collections import defaultdict

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from genome.models import Exon, Gene

GENE_TYPES = {'gene', 'pseudogene'}


def _attr(text, key):
    m = re.search(r'(?:^|;)' + key + r'=([^;]+)', text)
    return m.group(1) if m else None


class Command(BaseCommand):
    help = 'Import exons attached directly to genes (no transcript) from a GFF3'

    def add_arguments(self, parser):
        parser.add_argument('--assembly', type=int, required=True)
        parser.add_argument('--gff', required=True)

    def handle(self, *args, **o):
        rows = []
        with open(o['gff']) as fh:
            for line in fh:
                if line.startswith('#'):
                    continue
                p = line.rstrip('\n').split('\t')
                if len(p) == 9:
                    rows.append(p)
        # GFF ID -> (feature type, Name) for gene-level features
        genes_in_gff = {}
        for p in rows:
            if p[2] in GENE_TYPES:
                gid = _attr(p[8], 'ID')
                genes_in_gff[gid] = _attr(p[8], 'Name') or gid
        exons = defaultdict(list)
        for p in rows:
            parent = _attr(p[8], 'Parent')
            if p[2] == 'exon' and parent in genes_in_gff:
                exons[genes_in_gff[parent]].append((int(p[3]), int(p[4]), p[6]))

        targets = dict(Gene.objects.filter(assembly_id=o['assembly'], transcripts__isnull=True)
                       .values_list('gene_id', 'pk'))
        if not targets:
            raise CommandError('No genes without transcripts in this assembly')
        missing = [g for g in exons if g not in targets]
        objs = []
        for name, ex in exons.items():
            pk = targets.get(name)
            if pk is None:
                continue
            ordered = sorted(ex)
            if ordered and ordered[0][2] == '-':
                ordered = ordered[::-1]          # number exons 5'->3' along the gene
            for n, (s, e, _) in enumerate(ordered, 1):
                objs.append(Exon(gene_id=pk, transcript=None, start=s, end=e, exon_number=n))
        with transaction.atomic():
            deleted, _ = Exon.objects.filter(gene_id__in=targets.values(), transcript__isnull=True).delete()
            Exon.objects.bulk_create(objs, batch_size=2000)
        linked = len({o_.gene_id for o_ in objs})
        self.stdout.write(self.style.SUCCESS(
            f'replaced {deleted}; loaded {len(objs)} exons for {linked} genes '
            f'(genes without transcripts in DB: {len(targets)}; GFF genes with direct exons not matched: {len(missing)})'))
