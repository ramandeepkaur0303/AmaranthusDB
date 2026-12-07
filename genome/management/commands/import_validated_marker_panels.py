"""Load curated literature-backed Amaranthus marker and genotyping panels."""

from django.core.management.base import BaseCommand

from genome.models import PCRMarker


PANELS = [
    ('179 polymorphic SSRs', 'Panel: SSR', 'A. caudatus, A. cruentus, A. hypochondriacus; transferability examined in wild relatives', 'Diversity, fingerprinting, linkage mapping', '319 primer pairs screened; 179 polymorphic loci produced 731 alleles. Thirty-seven markers showed Mendelian segregation in a mapping population.', 'https://scholarsarchive.byu.edu/etd/1413/'),
    ('411 KASPar SNP assays', 'Panel: KASP SNP', 'Three grain species and A. hybridus', 'Genotyping and linkage mapping', 'Diversity screen of 41 accessions; all 411 markers placed in 16 linkage groups.', 'https://doi.org/10.3835/plantgenome2010.12.0027'),
    ('96 SNP assays using KASPar', 'Panel: KASP SNP', 'A. caudatus, A. hybridus', 'Peruvian germplasm diversity', 'Applied to 178 individuals representing 48 accessions.', 'https://doi.org/10.2135/cropsci2012.07.0413'),
    ('21 SSR markers', 'Panel: SSR', 'A. tricolor', 'Leafy-amaranth diversity and population structure', '153 alleles detected in 294 accessions; mean PIC 0.35.', 'https://pmc.ncbi.nlm.nih.gov/articles/PMC6977444/'),
    ('AH-SSR-V panel: 119 amplified SSRs', 'Panel: SSR', 'Developed in A. hypochondriacus; subset tested across 10 species', 'Diversity and cross-species transferability', '225 primer pairs tested; 119 amplified expected products. Of 45 markers examined across species, 33 were polymorphic.', 'https://doi.org/10.1007/s13205-021-02930-5'),
    ('36 polymorphic genomic SSRs', 'Panel: SSR', 'A. hypochondriacus', 'Diversity and population structure', '57 markers screened in 94 accessions; 36 polymorphic loci yielded 138 alleles.', 'https://doi.org/10.3390/agriculture13020431'),
    ('AmahySNP 64K array', 'Panel: SNP array', 'A. hypochondriacus', 'High-throughput genotyping, diversity, core collections and GWAS', 'Array contains 64,069 SNPs and was applied to 917 accessions; 24,203 SNPs formed the filtered diversity dataset.', 'https://doi.org/10.1186/s12870-025-07367-z'),
    ('Nine species-specific ITS SNPs, including ITS 73G', 'Panel: diagnostic SNP', 'Diversity panel spanning Amaranthus species; ITS 73G targets A. tuberculatus', 'Species identification and quantitative detection', 'Nine SNPs tested in 92 accessions; the A. tuberculatus assay was validated with simulated population samples.', 'https://doi.org/10.2135/cropsci2017.06.0359'),
    ('Three A. palmeri-specific KASP assays', 'Panel: KASP SNP', 'A. palmeri and eight other species', 'Identification of leaves and contaminated seed lots', 'Validated across 20 A. palmeri populations; accuracy exceeded 99.7%, including one seed among 200.', 'https://pubmed.ncbi.nlm.nih.gov/33442897/'),
    ('MU_657.2', 'Panel: sex marker', 'A. tuberculatus', 'Male-sex identification', 'Predicted sex with 98% accuracy in 327 additional Illinois and Missouri plants.', 'https://www.cambridge.org/core/journals/weed-science/article/sexspecific-markers-for-waterhemp-amaranthus-tuberculatus-and-palmer-amaranth-amaranthus-palmeri/9072C8D7BB4DBFE410417166CB791D0E'),
    ('PAMS_940; PAMS_1106', 'Panel: sex marker', 'A. palmeri', 'Male-sex identification', 'Each predicted sex with 96% accuracy in 48 plants from three additional Kansas populations.', 'https://www.cambridge.org/core/journals/weed-science/article/sexspecific-markers-for-waterhemp-amaranthus-tuberculatus-and-palmer-amaranth-amaranthus-palmeri/9072C8D7BB4DBFE410417166CB791D0E'),
    ('PPX2L DeltaG210 dPACS assay', 'Panel: resistance assay', 'A. rudis (waterhemp, commonly treated within A. tuberculatus) and four other Amaranthus species', 'Detection of a PPO-inhibitor resistance deletion', 'Established using 96 plants from 16 populations; concordant with Sanger sequencing and usable with leaf or seed DNA.', 'https://doi.org/10.1002/ps.5581'),
    ('ALS mutation assays and EPSPS copy-number assay', 'Panel: resistance assay', 'A. palmeri, A. tuberculatus', 'ALS-inhibitor and glyphosate-resistance diagnostics', 'Compared field accessions with known resistant and susceptible material; reported genotyping efficacy exceeded 98%.', 'https://www.sciencedirect.com/science/article/pii/S0008422024000472'),
]


class Command(BaseCommand):
    help = 'Import the curated, literature-backed Amaranthus marker-panel catalog.'

    def handle(self, *args, **options):
        created = updated = 0
        for name, marker_type, species, purpose, validation, source_url in PANELS:
            _, was_created = PCRMarker.objects.update_or_create(
                marker_name=name,
                marker_type=marker_type,
                defaults={
                    'pic_polymorphism': species,
                    'study_country': purpose,
                    'key_finding': validation,
                    'reference': source_url,
                },
            )
            created += was_created
            updated += not was_created
        self.stdout.write(self.style.SUCCESS(f'Imported {created} marker panels; updated {updated}.'))
