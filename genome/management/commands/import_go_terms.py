"""Load Gene Ontology term names from go-basic.obo into GOTerm (replaces existing rows).

Usage: python manage.py import_go_terms --obo data/reference/gene_ontology/go-basic.obo
"""
from django.core.management.base import BaseCommand
from django.db import transaction

from genome.models import GOTerm


class Command(BaseCommand):
    help = 'Import GO term names from an OBO file'

    def add_arguments(self, parser):
        parser.add_argument('--obo', required=True)

    def handle(self, *args, **o):
        release, terms, cur = '', [], None
        with open(o['obo']) as fh:
            for line in fh:
                line = line.rstrip('\n')
                if line.startswith('data-version:'):
                    release = line.split(':', 1)[1].strip()
                elif line == '[Term]':
                    cur = {'alt': []}
                    terms.append(cur)
                elif line.startswith('[') and line.endswith(']'):
                    cur = None
                elif cur is not None and ': ' in line:
                    k, v = line.split(': ', 1)
                    if k == 'id':
                        cur['id'] = v
                    elif k == 'name':
                        cur['name'] = v
                    elif k == 'namespace':
                        cur['ns'] = v
                    elif k == 'alt_id':
                        cur['alt'].append(v)
                    elif k == 'is_obsolete' and v == 'true':
                        cur['obsolete'] = True
        rows, seen = [], set()
        for t in terms:
            if 'id' not in t or t['id'] in seen:
                continue
            seen.add(t['id'])
            rows.append(GOTerm(go_id=t['id'], name=t.get('name', ''), namespace=t.get('ns', ''),
                               obsolete=t.get('obsolete', False), release=release))
        for t in terms:
            for alt in t.get('alt', []):
                if alt not in seen:
                    seen.add(alt)
                    rows.append(GOTerm(go_id=alt, name=t.get('name', ''), namespace=t.get('ns', ''),
                                       primary_id=t['id'], obsolete=t.get('obsolete', False), release=release))
        with transaction.atomic():
            GOTerm.objects.all().delete()
            GOTerm.objects.bulk_create(rows, batch_size=5000)
        self.stdout.write(self.style.SUCCESS(f'{len(rows)} GO IDs loaded (release {release})'))
