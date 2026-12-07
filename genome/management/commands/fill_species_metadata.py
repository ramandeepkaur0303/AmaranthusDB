from django.core.management.base import BaseCommand

from genome.models import Species


SPECIES_METADATA = {
    'Amaranthus acanthochiton': {
        'common_name': 'Greenstripe',
        'taxonomy_id': '',
        'native_range': 'Southwestern United States and northern Mexico',
        'chromosome_number': 32,
        'ploidy': '2n = 2x = 32',
        'description': (
            'Dioecious annual amaranth native to dry habitats of the southwestern United States and northern Mexico. '
            'It is represented in AmaranthusDB by haplotype-resolved chromosome-scale assemblies.'
        ),
        'economic_importance': (
            'Primarily important as a wild genetic resource for comparative genomics of dioecious amaranths. '
            'Seeds and young leaves have documented ethnobotanical food use.'
        ),
        'genome_highlights': (
            'Two chromosome-scale haplotype assemblies are available. The genome provides a useful comparison point '
            'for sex determination and structural variation in dioecious Amaranthus species.'
        ),
    },
    'Amaranthus arenicola': {
        'common_name': 'Sand amaranth, Sandhill amaranth',
        'taxonomy_id': '1454533',
        'native_range': 'Central and southern Great Plains of North America, extending into northern Mexico',
        'chromosome_number': 32,
        'ploidy': '2n = 2x = 32',
        'description': (
            'Dioecious annual species associated with sandy habitats, riverbeds, lakeshores, and disturbed fields. '
            'It is part of the dioecious amaranth group used for comparison with waterhemp and Palmer amaranth.'
        ),
        'economic_importance': (
            'A wild species of interest for studying dioecy, adaptation to sandy habitats, and comparative weed genomics.'
        ),
        'genome_highlights': (
            'Male and female haplotype-resolved assemblies are available, enabling comparisons with other dioecious '
            'Amaranthus genomes.'
        ),
    },
    'Amaranthus caudatus': {
        'description': (
            'Domesticated Andean grain amaranth grown for edible seed, leafy greens, and ornamental inflorescences.'
        ),
    },
    'Amaranthus cruentus': {
        'description': (
            'Major grain and vegetable amaranth cultivated in Mesoamerica, Africa, and Asia.'
        ),
    },
    'Amaranthus floridanus': {
        'common_name': 'Florida amaranth',
        'taxonomy_id': '1454541',
        'native_range': 'Florida, United States',
        'chromosome_number': 32,
        'ploidy': '2n = 2x = 32',
        'description': (
            'Rare dioecious annual amaranth historically known from moist and coastal habitats in Florida.'
        ),
        'economic_importance': (
            'Important as a rare endemic wild relative and as a comparative genome for dioecious Amaranthus biology.'
        ),
        'genome_highlights': (
            'Male and female chromosome-scale assemblies are available for comparative analyses of dioecy and '
            'sex-associated genomic regions.'
        ),
    },
    'Amaranthus hybridus': {
        'description': (
            'Wild smooth pigweed species and putative progenitor of several domesticated grain amaranths.'
        ),
    },
    'Amaranthus hypochondriacus': {
        'description': (
            'Mesoamerican grain amaranth and one of the principal reference species for Amaranthus genomics.'
        ),
    },
    'Amaranthus palmeri': {
        'description': (
            'Dioecious agricultural weed notable for rapid growth, herbicide resistance, and extensive genomic resources.'
        ),
    },
    'Amaranthus retroflexus': {
        'description': (
            'Cosmopolitan redroot pigweed species found in agricultural and disturbed habitats worldwide.'
        ),
    },
    'Amaranthus spinosus': {
        'common_name': 'Spiny amaranth, Spiny pigweed',
        'taxonomy_id': '124765',
        'native_range': 'Tropical Americas; now widespread in tropical and subtropical regions',
        'chromosome_number': 34,
        'ploidy': '2n = 2x = 34',
        'description': (
            'Annual amaranth recognized by paired spines at the nodes and widely distributed as a vegetable, weed, '
            'and wild relative.'
        ),
        'economic_importance': (
            'Consumed as a leafy vegetable in several regions and also managed as a weed in tropical agriculture, '
            'including rice-based systems.'
        ),
        'genome_highlights': (
            'Two haplotype assemblies are available, supporting comparative analyses with other diploid Amaranthus species.'
        ),
    },
    'Amaranthus tricolor': {
        'description': (
            'Vegetable amaranth widely cultivated for edible leaves and colorful ornamental forms.'
        ),
    },
    'Amaranthus tuberculatus': {
        'description': (
            'Dioecious waterhemp species and major herbicide-resistant weed of North American row-crop systems.'
        ),
    },
}


class Command(BaseCommand):
    help = 'Fill blank species metadata fields used by the species browser.'

    def add_arguments(self, parser):
        parser.add_argument('--overwrite', action='store_true',
                            help='Overwrite existing values instead of filling only blank fields.')

    def handle(self, *args, **options):
        overwrite = options['overwrite']
        updated = 0

        for species_name, fields in SPECIES_METADATA.items():
            try:
                species = Species.objects.get(name=species_name)
            except Species.DoesNotExist:
                self.stdout.write(self.style.WARNING(f'Missing species row: {species_name}'))
                continue

            changed = []
            for field, value in fields.items():
                if value in (None, ''):
                    continue
                current = getattr(species, field)
                if overwrite or current in (None, ''):
                    setattr(species, field, value)
                    changed.append(field)

            if changed:
                species.save(update_fields=changed)
                updated += 1
                self.stdout.write(self.style.SUCCESS(
                    f'{species_name}: updated {", ".join(changed)}'
                ))
            else:
                self.stdout.write(f'{species_name}: no changes')

        self.stdout.write(self.style.SUCCESS(f'Done. Updated {updated} species.'))
