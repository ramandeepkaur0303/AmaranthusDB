"""Register the Montgomery et al. (2020) Amaranthus draft assemblies in CoGe.

These are external CoGe records.  This command deliberately does not assign
local FASTA/GFF3 paths or download URLs, because AmaranthusDB does not yet host
copies of their sequence or annotation files.
"""

from django.core.management.base import BaseCommand
from django.db import transaction
from datetime import date

from genome.models import GenomeAssembly, Species


PAPER = 'Montgomery et al. (2020), Draft Genomes of Amaranthus tuberculatus, Amaranthus hybridus, and Amaranthus palmeri'

ASSEMBLIES = [
    {
        'accession': 'COGE_56882',
        'species': 'Amaranthus tuberculatus',
        'assembly_name': 'Male_WH_haplotype_contigs',
        'assembly_level': 'contig',
        'genome_size_mb': 572.851,
        'num_scaffolds': 841,
        'source_name': 'UIUC, Max Planck',
        'submitted': '2020-01-27',
        'description': 'Assembly of long reads trio-binned from a smooth pigweed x waterhemp hybrid, polished with Arrow.',
        'coge_id': 56882,
    },
    {
        'accession': 'COGE_56678',
        'species': 'Amaranthus tuberculatus',
        'assembly_name': 'Male_WH_Chromosomes',
        'assembly_level': 'chromosome',
        'genome_size_mb': 582.198,
        'num_scaffolds': 16,
        'source_name': 'UIUC_Detlef',
        'submitted': '2020-01-08',
        'description': 'Chromosome-scale version of the male waterhemp assembly.',
        'coge_id': 56678,
    },
    {
        'accession': 'COGE_57896',
        'species': 'Amaranthus tuberculatus',
        'assembly_name': 'POP1 Linkage Map',
        'assembly_level': 'scaffold',
        'genome_size_mb': 424.254,
        'num_scaffolds': 16,
        'source_name': 'Linkage map from POP1 pseudo-F2 population',
        'submitted': '2020-05-05',
        'description': 'Linkage-map scaffolding of CoGe genome 56882 using the POP1 pseudo-F2 population.',
        'coge_id': 57896,
    },
    {
        'accession': 'COGE_57427',
        'species': 'Amaranthus hybridus',
        'assembly_name': 'hybridus polished contigs',
        'assembly_level': 'contig',
        'genome_size_mb': 402.982,
        'num_scaffolds': 640,
        'source_name': 'UIUC, Max Planck',
        'submitted': '2020-03-31',
        'description': 'Polished contigs of the trio-binned Amaranthus hybridus assembly.',
        'coge_id': 57427,
    },
    {
        'accession': 'COGE_57429',
        'species': 'Amaranthus hybridus',
        'assembly_name': 'hybridus contigs scaffolded to hypochondriacus',
        'assembly_level': 'scaffold',
        'genome_size_mb': 411.834,
        'num_scaffolds': 48,
        'source_name': 'UIUC, Max Planck',
        'submitted': '2020-03-31',
        'description': 'Polished A. hybridus contigs scaffolded to A. hypochondriacus pseudochromosomes with REVEAL finishing.',
        'coge_id': 57429,
    },
    {
        'accession': 'COGE_55760',
        'species': 'Amaranthus palmeri',
        'assembly_name': 'BASF_male_scaffolds',
        'assembly_level': 'scaffold',
        'genome_size_mb': 408.192,
        'num_scaffolds': 303,
        'source_name': 'BASF',
        'submitted': '2019-09-27',
        'description': 'Male Amaranthus palmeri scaffold assembly deposited with the Montgomery et al. study.',
        'coge_id': 55760,
    },
]


class Command(BaseCommand):
    help = 'Register the six Montgomery et al. (2020) Tranel Lab CoGe assemblies.'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='Report changes without writing to the database.')

    @transaction.atomic
    def handle(self, *args, **options):
        dry_run = options['dry_run']
        created = updated = unchanged = 0

        for entry in ASSEMBLIES:
            species = Species.objects.get(name=entry['species'])
            source_url = f"https://genomevolution.org/coge/GenomeInfo.pl?gid={entry['coge_id']}"
            defaults = {
                'assembly_name': entry['assembly_name'],
                'assembly_level': entry['assembly_level'],
                'genome_size_mb': entry['genome_size_mb'],
                'num_scaffolds': entry['num_scaffolds'],
                'annotation_source': PAPER,
                'submitter': f"{entry['source_name']}; Tranel Lab / University of Illinois Urbana-Champaign",
                'release_date': date.fromisoformat(entry['submitted']),
                'source_url': source_url,
                'notes': f"CoGe genome {entry['coge_id']}. {entry['description']} External CoGe record; FASTA and GFF3 are not hosted locally in AmaranthusDB.",
                'local_fasta_path': '',
                'local_gff3_path': '',
                'fasta_url': '',
                'gff3_url': '',
            }
            assembly, was_created = GenomeAssembly.objects.get_or_create(
                species=species,
                assembly_accession=entry['accession'],
                defaults=defaults,
            )

            if was_created:
                created += 1
                self.stdout.write(f"+ {entry['species']} / {entry['accession']}")
                continue

            changed = []
            for field, value in defaults.items():
                if getattr(assembly, field) != value:
                    setattr(assembly, field, value)
                    changed.append(field)
            if changed:
                updated += 1
                assembly.save(update_fields=changed)
                self.stdout.write(f"~ {entry['species']} / {entry['accession']} updated")
            else:
                unchanged += 1

        if dry_run:
            transaction.set_rollback(True)
            self.stdout.write(self.style.WARNING(f"Dry run: would create {created}, update {updated}, leave {unchanged} unchanged."))
        else:
            self.stdout.write(self.style.SUCCESS(f"Done: created {created}, updated {updated}, unchanged {unchanged}."))
