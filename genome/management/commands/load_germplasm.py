"""
Load amaranth germplasm passport data from Amaranthus_Germplasm_Passport_Database.xlsx
into the GermplasmAccession model.

Usage:
    python manage.py load_germplasm --xlsx path/to/file.xlsx [--clear]
"""
import openpyxl
from django.core.management.base import BaseCommand
from genome.models import GermplasmAccession, Species


class Command(BaseCommand):
    help = 'Load amaranth germplasm passport data from Excel into GermplasmAccession model'

    def add_arguments(self, parser):
        parser.add_argument('--xlsx', required=True, help='Path to Excel file')
        parser.add_argument('--sheet', default='Passport Master Index', help='Sheet name')
        parser.add_argument('--clear', action='store_true', help='Delete existing records first')

    def handle(self, *args, **opts):
        xlsx_path = opts['xlsx']
        sheet_name = opts['sheet']

        if opts['clear']:
            deleted, _ = GermplasmAccession.objects.all().delete()
            self.stdout.write(f"Cleared {deleted} existing germplasm records.")

        wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
        ws = wb[sheet_name]

        # Row 2 has actual column headers in this file
        headers = [c.value for c in list(ws.iter_rows(min_row=2, max_row=2))[0]]
        self.stdout.write(f"Headers: {headers}")

        col_map = {}
        for i, h in enumerate(headers):
            if not h:
                continue
            hl = h.strip().lower()
            if 'accession id' in hl or 'grin' in hl or 'pi#' in hl:
                col_map['accession_id'] = i
            elif 'accession name' in hl or 'cultivar' in hl:
                col_map['accession_name'] = i
            elif hl == 'species':
                col_map['species_name'] = i
            elif 'institution' in hl:
                col_map['institution'] = i
            elif 'country' in hl:
                col_map['country'] = i
            elif 'state' in hl or 'province' in hl or 'region' in hl:
                col_map['state_region'] = i
            elif 'collection type' in hl:
                col_map['collection_type'] = i
            elif 'grain color' in hl:
                col_map['grain_color'] = i
            elif 'plant type' in hl:
                col_map['plant_type'] = i
            elif 'grain yield' in hl or 'yield' in hl:
                col_map['grain_yield'] = i
            elif 'protein' in hl:
                col_map['protein_pct'] = i
            elif 'key trait' in hl or 'use' in hl:
                col_map['key_trait'] = i
            elif 'pedigree' in hl or 'source' in hl:
                col_map['pedigree'] = i
            elif 'molecular' in hl:
                col_map['molecular_data'] = i
            elif 'reference' in hl or 'year' in hl:
                col_map['reference'] = i

        self.stdout.write(f"Column mapping: {col_map}")

        # Cache species lookup
        species_cache = {}
        for sp in Species.objects.all():
            species_cache[sp.name.lower()] = sp

        created = 0
        skipped = 0
        batch = []

        for row in ws.iter_rows(min_row=3, values_only=True):
            vals = list(row)
            if not vals or not vals[0]:
                continue

            def get(key, default=''):
                idx = col_map.get(key)
                if idx is None or idx >= len(vals):
                    return default
                v = vals[idx]
                if v is None:
                    return default
                return str(v).strip()

            acc_id = get('accession_id')
            acc_name = get('accession_name')
            if not acc_id and not acc_name:
                skipped += 1
                continue
            if not acc_id:
                acc_id = f"AM-{created + 1:04d}"

            # Match species
            sp_str = get('species_name')
            species = None
            if sp_str:
                sp_lower = sp_str.lower()
                for key, sp_obj in species_cache.items():
                    if key in sp_lower or sp_lower in key:
                        species = sp_obj
                        break

            gy = get('grain_yield')
            if gy:
                try:
                    gy = str(int(float(gy)))
                except (ValueError, TypeError):
                    pass

            pp = get('protein_pct')
            if pp:
                try:
                    pp = str(float(pp))
                except (ValueError, TypeError):
                    pass

            batch.append(GermplasmAccession(
                accession_id=acc_id,
                accession_name=acc_name or '',
                species=species,
                species_name=sp_str,
                institution=get('institution'),
                country=get('country'),
                state_region=get('state_region'),
                collection_type=get('collection_type'),
                grain_color=get('grain_color'),
                plant_type=get('plant_type'),
                grain_yield=gy,
                protein_pct=pp,
                key_trait=get('key_trait'),
                pedigree=get('pedigree'),
                molecular_data=get('molecular_data'),
                reference=get('reference'),
            ))
            created += 1

        if batch:
            GermplasmAccession.objects.bulk_create(batch, ignore_conflicts=True)

        wb.close()
        self.stdout.write(self.style.SUCCESS(
            f"Done. Created {created} germplasm accessions, skipped {skipped} empty rows."
        ))
