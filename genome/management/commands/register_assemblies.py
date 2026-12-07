"""
register_assemblies — Bulk-register all known Amaranthus assemblies from NCBI.

Creates Species + GenomeAssembly rows for every assembly in the curated list.
Does NOT load genes — use load_genome for that.

Usage:
  python manage.py register_assemblies
  python manage.py register_assemblies --dry-run
"""

from datetime import date

from django.core.management.base import BaseCommand
from django.db import transaction

from genome.models import GenomeAssembly, Species

# ── curated assembly list from NCBI ──────────────────────────────────────
# Each entry: (assembly_name, accession, organism, cultivar, isolate, sex,
#              annotation, level, release_date, wgs, num_scaffolds, paired)

ASSEMBLIES = [
    {
        'assembly_name': 'Amaranthus_tuberculatus.hap1.v01',
        'accession': 'GCA_054443085.1',
        'organism': 'Amaranthus tuberculatus',
        'cultivar': '', 'isolate': 'WUS', 'sex': 'male',
        'annotation': '', 'level': 'chromosome',
        'release_date': '2026-01-09', 'num_scaffolds': 16,
        'paired': '',
    },
    {
        'assembly_name': 'Amaranthus_palmeri.hap1.genome.v01',
        'accession': 'GCA_051800445.1',
        'organism': 'Amaranthus palmeri',
        'cultivar': '', 'isolate': 'IWGC-01-2024', 'sex': '',
        'annotation': '', 'level': 'chromosome',
        'release_date': '2025-08-04', 'num_scaffolds': 99,
        'paired': '',
    },
    {
        'assembly_name': 'Ahypochondriacus_v3',
        'accession': 'GCA_977020195.1',
        'organism': 'Amaranthus hypochondriacus',
        'cultivar': '', 'isolate': '', 'sex': '',
        'annotation': 'Annotation submitted by University of Cologne',
        'level': 'chromosome',
        'release_date': '2025-11-07', 'num_scaffolds': 232,
        'paired': '',
        'source_url': 'https://www.ebi.ac.uk/ena/browser/view/GCA_977020195.1',
    },
    # GCA_026212465.1 (GenBank twin of the RefSeq record below) is intentionally not registered:
    # it duplicated A. tricolor and was removed from the database on 2026-12-02 (old id 46).
    {
        'assembly_name': 'ASM2621246v1',
        'accession': 'GCF_026212465.1',
        'organism': 'Amaranthus tricolor',
        'cultivar': 'Red', 'isolate': 'AtriRed21', 'sex': '',
        'annotation': 'GCF_026212465.1-RS_2023_06',
        'level': 'chromosome',
        'release_date': '2022-11-18', 'num_scaffolds': 48,
        'paired': 'GCA_026212465.1',
        'is_reference': True,
    },
    {
        'assembly_name': 'Amaranthus_retroflexus.v01',
        'accession': 'GCA_051827135.1',
        'organism': 'Amaranthus retroflexus',
        'cultivar': '', 'isolate': 'IWGC-02-2024', 'sex': '',
        'annotation': '', 'level': 'chromosome',
        'release_date': '2025-08-05', 'num_scaffolds': 26,
        'paired': '',
    },
    {
        'assembly_name': 'ASM5526604v1',
        'accession': 'GCA_055266045.1',
        'organism': 'Amaranthus caudatus',
        'cultivar': '', 'isolate': 'CZ032', 'sex': '',
        'annotation': '', 'level': 'chromosome',
        'release_date': '2026-02-17', 'num_scaffolds': 186,
        'paired': '',
    },
    {
        'assembly_name': 'ASM4840697v1',
        'accession': 'GCA_048406975.1',
        'organism': 'Amaranthus hybridus',
        'cultivar': '', 'isolate': 'IWGC-03-2024', 'sex': '',
        'annotation': '', 'level': 'chromosome',
        'release_date': '2025-03-05', 'num_scaffolds': 49,
        'paired': '',
    },
    {
        'assembly_name': 'ASM4898754v1',
        'accession': 'GCA_048987545.1',
        'organism': 'Amaranthus cruentus',
        'cultivar': 'Hopi Red', 'isolate': '', 'sex': '',
        'annotation': '', 'level': 'contig',
        'release_date': '2025-03-26', 'num_scaffolds': 1195,
        'paired': '',
    },
    {
        'assembly_name': 'Amaranthus_tuberculatus.hap2.v01',
        'accession': 'GCA_054443075.1',
        'organism': 'Amaranthus tuberculatus',
        'cultivar': '', 'isolate': 'WUS', 'sex': 'male',
        'annotation': '', 'level': 'chromosome',
        'release_date': '2026-01-09', 'num_scaffolds': 16,
        'paired': '',
    },
    {
        'assembly_name': 'Amaranthus_palmeri.hap2.genome.v01',
        'accession': 'GCA_051800465.1',
        'organism': 'Amaranthus palmeri',
        'cultivar': '', 'isolate': 'IWGC-01-2024', 'sex': '',
        'annotation': '', 'level': 'chromosome',
        'release_date': '2025-08-04', 'num_scaffolds': 89,
        'paired': '',
    },
    {
        'assembly_name': 'IBAB_Ahyp_2.0',
        'accession': 'GCA_000753965.2',
        'organism': 'Amaranthus hypochondriacus',
        'cultivar': '', 'isolate': 'AhG2s', 'sex': '',
        'annotation': '', 'level': 'chromosome',
        'release_date': '2020-10-02', 'num_scaffolds': 1567,
        'paired': '',
    },
    {
        'assembly_name': 'ASM1942575v1',
        'accession': 'GCA_019425755.1',
        'organism': 'Amaranthus cruentus',
        'cultivar': 'Arusha', 'isolate': '', 'sex': '',
        'annotation': '', 'level': 'chromosome',
        'release_date': '2021-07-30', 'num_scaffolds': 625,
        'paired': '',
    },
    {
        'assembly_name': 'ASM1977607v1',
        'accession': 'GCA_019776075.1',
        'organism': 'Amaranthus palmeri',
        'cultivar': 'PI632235', 'isolate': '', 'sex': 'male',
        'annotation': '', 'level': 'contig',
        'release_date': '2021-08-26', 'num_scaffolds': 1664,
        'paired': '',
    },
    {
        'assembly_name': 'ASM1977601v1',
        'accession': 'GCA_019776015.1',
        'organism': 'Amaranthus palmeri',
        'cultivar': '', 'isolate': '13', 'sex': '',
        'annotation': '', 'level': 'contig',
        'release_date': '2021-08-26', 'num_scaffolds': 1799,
        'paired': '',
    },
    {
        'assembly_name': 'ASM5205870v1',
        'accession': 'GCA_052058705.1',
        'organism': 'Amaranthus hypochondriacus',
        'cultivar': 'New Mexico', 'isolate': '', 'sex': '',
        'annotation': '', 'level': 'contig',
        'release_date': '2025-08-15', 'num_scaffolds': 1640,
        'paired': '',
    },
    {
        'assembly_name': 'ASM5191215v1',
        'accession': 'GCA_051912155.1',
        'organism': 'Amaranthus hypochondriacus',
        'cultivar': 'V1063769', 'isolate': '', 'sex': '',
        'annotation': '', 'level': 'scaffold',
        'release_date': '2025-08-11', 'num_scaffolds': 803,
        'paired': '',
    },
    {
        'assembly_name': 'ASM5191213v1',
        'accession': 'GCA_051912135.1',
        'organism': 'Amaranthus hypochondriacus',
        'cultivar': 'V1060472', 'isolate': '', 'sex': '',
        'annotation': '', 'level': 'scaffold',
        'release_date': '2025-08-11', 'num_scaffolds': 735,
        'paired': '',
    },
    {
        'assembly_name': 'ASM5191209v1',
        'accession': 'GCA_051912095.1',
        'organism': 'Amaranthus hypochondriacus',
        'cultivar': 'V1062433', 'isolate': '', 'sex': '',
        'annotation': '', 'level': 'scaffold',
        'release_date': '2025-08-11', 'num_scaffolds': 760,
        'paired': '',
    },
    {
        'assembly_name': 'ASM5191219v1',
        'accession': 'GCA_051912195.1',
        'organism': 'Amaranthus hypochondriacus',
        'cultivar': 'V1050446', 'isolate': '', 'sex': '',
        'annotation': '', 'level': 'scaffold',
        'release_date': '2025-08-11', 'num_scaffolds': 843,
        'paired': '',
    },
    {
        'assembly_name': 'ASM18065v1',
        'accession': 'GCA_000180655.1',
        'organism': 'Amaranthus tuberculatus',
        'cultivar': '', 'isolate': '', 'sex': '',
        'annotation': '', 'level': 'contig',
        'release_date': '2009-06-22', 'num_scaffolds': 15440,
        'paired': '',
    },
    {
        'assembly_name': 'ASM2621670v1',
        'accession': 'GCA_026216705.1',
        'organism': 'Amaranthus tricolor',
        'cultivar': 'Green', 'isolate': 'AtriGrn21', 'sex': '',
        'annotation': '', 'level': 'contig',
        'release_date': '2022-11-16', 'num_scaffolds': 3339,
        'paired': '',
    },
    {
        'assembly_name': 'ASM5205856v1',
        'accession': 'GCA_052058565.1',
        'organism': 'Amaranthus caudatus',
        'cultivar': 'Coral fountain', 'isolate': '', 'sex': '',
        'annotation': '', 'level': 'contig',
        'release_date': '2025-08-15', 'num_scaffolds': 1093,
        'paired': '',
    },
    {
        'assembly_name': 'ASM5205881v1',
        'accession': 'GCA_052058815.1',
        'organism': 'Amaranthus cruentus',
        'cultivar': 'Golden Giant', 'isolate': '', 'sex': '',
        'annotation': '', 'level': 'contig',
        'release_date': '2025-08-15', 'num_scaffolds': 1130,
        'paired': '',
    },
    {
        'assembly_name': 'ASM5205879v1',
        'accession': 'GCA_052058795.1',
        'organism': 'Amaranthus caudatus',
        'cultivar': 'Emerald tassel', 'isolate': '', 'sex': '',
        'annotation': '', 'level': 'contig',
        'release_date': '2025-08-15', 'num_scaffolds': 1010,
        'paired': '',
    },
    {
        'assembly_name': 'ASM5191221v1',
        'accession': 'GCA_051912215.1',
        'organism': 'Amaranthus cruentus',
        'cultivar': 'V1044371', 'isolate': '', 'sex': '',
        'annotation': '', 'level': 'scaffold',
        'release_date': '2025-08-11', 'num_scaffolds': 695,
        'paired': '',
    },
    {
        'assembly_name': 'ASM5140305v1',
        'accession': 'GCA_051403055.1',
        'organism': 'Amaranthus cruentus',
        'cultivar': 'V1044437', 'isolate': '', 'sex': '',
        'annotation': '', 'level': 'scaffold',
        'release_date': '2025-07-18', 'num_scaffolds': 767,
        'paired': '',
    },
    {
        'assembly_name': 'ASM5140303v1',
        'accession': 'GCA_051403035.1',
        'organism': 'Amaranthus cruentus',
        'cultivar': 'V1061487', 'isolate': '', 'sex': '',
        'annotation': '', 'level': 'scaffold',
        'release_date': '2025-07-18', 'num_scaffolds': 877,
        'paired': '',
    },
    {
        'assembly_name': 'ASM5191211v1',
        'accession': 'GCA_051912115.1',
        'organism': 'Amaranthus cruentus',
        'cultivar': 'V1061494', 'isolate': '', 'sex': '',
        'annotation': '', 'level': 'scaffold',
        'release_date': '2025-08-11', 'num_scaffolds': 1039,
        'paired': '',
    },
    {
        'assembly_name': 'ASM2576569v1',
        'accession': 'GCA_025765695.1',
        'organism': 'Amaranthus palmeri',
        'cultivar': '', 'isolate': 'GR', 'sex': '',
        'annotation': '', 'level': 'scaffold',
        'release_date': '2022-10-20', 'num_scaffolds': 20269,
        'paired': '',
    },
]

# Taxonomy IDs for Amaranthus species
TAXON_IDS = {
    'Amaranthus tuberculatus': '35936',
    'Amaranthus palmeri': '108614',
    'Amaranthus hypochondriacus': '28502',
    'Amaranthus tricolor': '55667',
    'Amaranthus retroflexus': '4570',
    'Amaranthus caudatus': '4574',
    'Amaranthus hybridus': '4572',
    'Amaranthus cruentus': '4576',
}


def build_datasets_url(accession):
    return f'https://www.ncbi.nlm.nih.gov/datasets/genome/{accession}/'


def build_ftp_base(accession, assembly_name):
    digits = accession.split('_', 1)[1].split('.', 1)[0]
    chunks = [digits[i:i + 3] for i in range(0, len(digits), 3)]
    joined = f'{accession}_{assembly_name}'
    return 'https://ftp.ncbi.nlm.nih.gov/genomes/all/{prefix}/{path}/{joined}'.format(
        prefix=accession[:3],
        path='/'.join(chunks),
        joined=joined,
    )


def build_fasta_url(accession, assembly_name):
    base = build_ftp_base(accession, assembly_name)
    joined = f'{accession}_{assembly_name}'
    return f'{base}/{joined}_genomic.fna.gz'


def build_gff3_url(accession, assembly_name):
    base = build_ftp_base(accession, assembly_name)
    joined = f'{accession}_{assembly_name}'
    return f'{base}/{joined}_genomic.gff.gz'


class Command(BaseCommand):
    help = 'Register all known Amaranthus assemblies from NCBI.'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        created_sp = 0
        created_asm = 0
        updated_asm = 0
        skipped = 0

        for entry in ASSEMBLIES:
            org = entry['organism']
            acc = entry['accession']

            if dry_run:
                self.stdout.write(f'  [dry-run] {org} / {acc}')
                continue

            # Species
            species, sp_new = Species.objects.get_or_create(
                name=org,
                defaults={
                    'common_name': '',
                    'family': 'Amaranthaceae',
                    'order': 'Caryophyllales',
                    'clade': 'Eudicots',
                    'taxonomy_id': TAXON_IDS.get(org, ''),
                },
            )
            if sp_new:
                created_sp += 1

            # Build notes from metadata
            notes_parts = []
            if entry.get('cultivar'):
                notes_parts.append(f"Cultivar: {entry['cultivar']}")
            if entry.get('isolate'):
                notes_parts.append(f"Isolate: {entry['isolate']}")
            if entry.get('sex'):
                notes_parts.append(f"Sex: {entry['sex']}")
            if entry.get('paired'):
                notes_parts.append(f"Paired accession: {entry['paired']}")

            defaults = {
                'assembly_name': entry['assembly_name'],
                'assembly_level': entry['level'],
                'annotation_source': entry.get('annotation', ''),
                'release_date': date.fromisoformat(entry['release_date']),
                'num_scaffolds': entry.get('num_scaffolds'),
                'is_reference': entry.get('is_reference', False),
                'notes': '; '.join(notes_parts),
                'source_url': entry.get('source_url') or build_datasets_url(acc),
                'fasta_url': build_fasta_url(acc, entry['assembly_name']),
                'gff3_url': build_gff3_url(acc, entry['assembly_name']),
            }

            assembly, asm_new = GenomeAssembly.objects.get_or_create(
                species=species,
                assembly_accession=acc,
                defaults=defaults,
            )
            if asm_new:
                created_asm += 1
                self.stdout.write(f'  + {org} / {acc} ({entry["assembly_name"]})')
            else:
                changed = []
                for field, value in defaults.items():
                    if getattr(assembly, field) != value:
                        setattr(assembly, field, value)
                        changed.append(field)
                if changed:
                    assembly.save(update_fields=changed)
                    updated_asm += 1
                    self.stdout.write(f'  ~ {org} / {acc} updated: {", ".join(changed)}')
                else:
                    skipped += 1

        if dry_run:
            self.stdout.write(self.style.WARNING(f'Dry run. {len(ASSEMBLIES)} entries.'))
        else:
            self.stdout.write(self.style.SUCCESS(
                f'Done. Species created: {created_sp}, '
                f'Assemblies created: {created_asm}, '
                f'Assemblies updated: {updated_asm}, '
                f'Already existed: {skipped}'
            ))
