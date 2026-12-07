"""
Populate species wiki content for AmaranthusDB.
Compiles knowledge from various sources into detailed wiki pages.
"""
from django.core.management.base import BaseCommand
from genome.models import Species


WIKI_DATA = {
    'Amaranthus caudatus': {
        'common_name': 'Love-lies-bleeding, Kiwicha',
        'native_range': 'South America (Andes region: Peru, Bolivia, Ecuador)',
        'chromosome_number': 32,
        'ploidy': '2n = 2x = 32',
        'economic_importance': (
            'One of the three principal grain amaranth species domesticated in the Americas. '
            'Kiwicha (Quechua name) has been cultivated in the Andes for over 4,000 years as a pseudocereal. '
            'Seeds are high in protein (14-18%), lysine, and minerals. Used for flour, popped grain, porridge, and beverages. '
            'Young leaves consumed as a nutritious vegetable. The long, drooping inflorescences make it popular as an ornamental. '
            'Increasingly studied as a climate-resilient crop due to C4 photosynthesis and drought tolerance.'
        ),
        'genome_highlights': (
            'Genome size ~500 Mb. Diploid (2n=32). Closely related to A. quitensis (wild progenitor). '
            'Part of the Hybridus complex along with A. hybridus, A. cruentus, and A. hypochondriacus. '
            'Shows significant genetic diversity across Andean landraces. '
            'C4 photosynthesis pathway genes well-characterized. Betalain pigment biosynthesis genes identified.'
        ),
        'wiki_content': (
            '## Taxonomy & Classification\n\n'
            '**Amaranthus caudatus** L. belongs to the family Amaranthaceae, order Caryophyllales. '
            'It is one of three domesticated grain amaranths, alongside *A. cruentus* and *A. hypochondriacus*. '
            'The species is part of the *Hybridus* clade, which includes the putative wild ancestor *A. hybridus*.\n\n'
            '## Morphology\n\n'
            'An annual herb growing 1-2.5 m tall with erect to decumbent stems. Leaves are alternate, ovate to rhomboid, '
            '5-15 cm long. The most distinctive feature is the long, pendulous inflorescence (thyrse) that can reach '
            '30-90 cm, typically deep red to magenta, giving rise to the common name "love-lies-bleeding." '
            'Seeds are small (1-1.5 mm), lenticular, pale cream to white in grain cultivars.\n\n'
            '## Origin & Domestication\n\n'
            'Domesticated in the Andean region of South America approximately 4,000-6,000 years ago. '
            'Archaeological evidence from Peru and Bolivia shows grain amaranth use dating to at least 4,000 BP. '
            'The wild progenitor is believed to be *A. quitensis* or *A. hybridus*. '
            'Spread throughout South America and later to Asia and Africa during the Columbian Exchange.\n\n'
            '## Nutritional Profile\n\n'
            '- **Protein**: 14-18% (higher than most cereals)\n'
            '- **Lysine**: ~5% of protein (2-3x higher than wheat)\n'
            '- **Fat**: 6-8% (rich in squalene and unsaturated fatty acids)\n'
            '- **Minerals**: High in calcium, iron, magnesium, phosphorus\n'
            '- **Fiber**: 3-5%\n'
            '- **Starch**: Small granules (1-3 μm), easily digestible\n\n'
            '## Genomics\n\n'
            'Diploid species with 2n = 2x = 32 chromosomes. Genome size approximately 500 Mb. '
            'Multiple genome assemblies are available at chromosome-level resolution. '
            'The species exhibits C4 photosynthesis (NAD-ME subtype), making it highly efficient in carbon fixation. '
            'Key gene families include betalain biosynthesis (CYP76AD, DODA, cDOPA5GT), '
            'seed storage proteins (amaranthin, globulins), and drought-responsive transcription factors.\n\n'
            '## Agricultural Significance\n\n'
            'Grown primarily in Peru, Bolivia, Ecuador, and increasingly in India, China, and East Africa. '
            'Tolerant to drought, salinity, and poor soils. Short growing season (90-120 days). '
            'Yield potential: 1,000-3,000 kg/ha under good management. '
            'Recognized as a "future crop" by FAO for food security in developing countries.\n\n'
            '## Key References\n\n'
            '- Stetter & Schmid (2017) Analysis of phylogenetic relationships and genome size evolution of the Amaranthus genus. *Mol Phylogenet Evol*\n'
            '- Lightfoot et al. (2017) Single-molecule sequencing and Hi-C-based proximity-guided assembly of amaranth genome. *GigaScience*\n'
            '- Clouse et al. (2016) The amaranth genome: genome, transcriptome, and physical map assembly. *The Plant Genome*'
        ),
    },

    'Amaranthus cruentus': {
        'common_name': 'Red amaranth, African amaranth, Mexican grain amaranth',
        'native_range': 'Central America and Mexico (Mesoamerica)',
        'chromosome_number': 34,
        'ploidy': '2n = 2x = 34',
        'economic_importance': (
            'Major grain amaranth cultivated in Africa, Central America, and Asia. '
            'Dual-purpose crop: both grain and leafy vegetable. In Africa, it is one of the most important indigenous vegetables. '
            'Seeds used for flour, porridge, and traditional foods. Rich in protein and micronutrients. '
            'Drought-tolerant C4 crop suitable for marginal lands. Growing commercial interest as a health food.'
        ),
        'genome_highlights': (
            'Genome size ~500 Mb. Some accessions reported as 2n=34. '
            'Shows evidence of ancient whole-genome duplication shared with other Caryophyllales. '
            'Extensive genetic diversity across African and American germplasm. '
            'Key genomic resources include multiple chromosome-level assemblies.'
        ),
        'wiki_content': (
            '## Taxonomy & Classification\n\n'
            '**Amaranthus cruentus** L. is a grain and vegetable amaranth species in the family Amaranthaceae. '
            'Closely allied to *A. hybridus* (putative wild ancestor). Part of the *Hybridus* clade alongside '
            '*A. caudatus* and *A. hypochondriacus*.\n\n'
            '## Morphology\n\n'
            'Annual herb, 1-2 m tall, with robust erect stems often tinged red or purple. '
            'Leaves broadly ovate to lanceolate, 5-20 cm. Inflorescences erect or slightly nodding, '
            'dense, often deep red to purple. Seeds small (1-1.5 mm), dark to light colored depending on cultivar.\n\n'
            '## Origin & Domestication\n\n'
            'Domesticated in Mesoamerica (present-day Mexico and Guatemala) approximately 5,000-6,000 years ago. '
            'Was a staple crop of the Aztec civilization, where it held both nutritional and ceremonial significance. '
            'Suppressed during Spanish colonization but persisted in rural areas. '
            'Introduced to Africa in the 17th-18th century; now widely cultivated across sub-Saharan Africa.\n\n'
            '## Nutritional Profile\n\n'
            '- **Protein**: 13-17%\n'
            '- **Lysine**: High (complementary to cereal grains)\n'
            '- **Leaves**: Rich in vitamins A, C, folate; calcium and iron\n'
            '- **Seeds**: Good source of dietary fiber and minerals\n'
            '- **Anti-nutritional factors**: Low levels of phytate and tannins\n\n'
            '## Genomics\n\n'
            'Chromosome number 2n = 34. Genome size ~500 Mb. '
            'Multiple high-quality genome assemblies available. '
            'Comparative genomics shows high synteny with *A. hypochondriacus*. '
            'Betalain biosynthesis, seed size QTLs, and drought tolerance genes mapped.\n\n'
            '## Agricultural Significance\n\n'
            'Most widely grown amaranth in Africa (Nigeria, Kenya, Tanzania, South Africa). '
            'Critical for food security as a fast-growing leafy vegetable (harvested 3-4 weeks after planting). '
            'Grain types grown in Mexico, Guatemala, and increasingly in temperate zones. '
            'Tolerant to heat, drought, and low soil fertility.\n\n'
            '## Key References\n\n'
            '- Ma et al. (2021) Chromosome-level genome assembly of *Amaranthus cruentus*. *Front Plant Sci*\n'
            '- Achigan-Dako et al. (2014) Current knowledge on Amaranthus spp. *Euphytica*\n'
            '- Stetter et al. (2020) Genetic diversity and population structure in grain amaranth. *Theor Appl Genet*'
        ),
    },

    'Amaranthus hybridus': {
        'common_name': 'Smooth pigweed, Slim amaranth, Green amaranth',
        'native_range': 'Americas (widespread from North to South America)',
        'chromosome_number': 32,
        'ploidy': '2n = 2x = 32',
        'economic_importance': (
            'Wild ancestor of the three grain amaranths (A. caudatus, A. cruentus, A. hypochondriacus). '
            'Consumed as a leafy vegetable in parts of Africa and Asia. Also an agricultural weed. '
            'Important genetic resource for crop improvement through its wide genetic diversity.'
        ),
        'genome_highlights': (
            'Genome size ~465 Mb. Diploid (2n=32). Serves as the wild progenitor/reference for understanding '
            'domestication genetics of grain amaranths. Hybridizes freely with cultivated species. '
            'Contains the full complement of genes modified during domestication (seed size, branching, shattering).'
        ),
        'wiki_content': (
            '## Taxonomy & Classification\n\n'
            '**Amaranthus hybridus** L. is a wild species in the family Amaranthaceae that serves as the putative '
            'ancestor of the three domesticated grain amaranths. The name "hybridus" reflects early botanical '
            'confusion about its hybrid origin, though it is a distinct species.\n\n'
            '## Morphology\n\n'
            'Annual herb, 0.3-2 m tall. Stems erect, branching, often green but sometimes reddish. '
            'Leaves ovate to rhomboid, 3-10 cm. Inflorescences terminal and axillary, '
            'typically green, erect to slightly nodding. Seeds small (1 mm), shiny black, lens-shaped.\n\n'
            '## Distribution & Ecology\n\n'
            'Native throughout the Americas from the eastern United States to Argentina. '
            'Now naturalized worldwide as a cosmopolitan weed. Thrives in disturbed habitats, '
            'agricultural fields, roadsides, and waste areas. C4 photosynthesis enables competitive advantage '
            'in warm climates.\n\n'
            '## Role in Amaranth Domestication\n\n'
            'Phylogenetic and population genetic studies strongly support *A. hybridus* as the primary wild '
            'progenitor of grain amaranths. Key domestication traits include:\n'
            '- Increased seed size (from ~1 mm to ~1.5 mm)\n'
            '- Loss of seed shattering\n'
            '- Reduced branching / compact inflorescence\n'
            '- Light-colored seeds (loss of black testa pigment)\n'
            '- Increased starch content\n\n'
            '## Genomics\n\n'
            'Diploid with 2n = 2x = 32 chromosomes. Genome size ~465 Mb, among the smallest in *Amaranthus*. '
            'The compact genome makes it a useful reference for comparative genomics. '
            'Freely hybridizes with cultivated species — important consideration for gene flow studies '
            'and herbicide resistance evolution.\n\n'
            '## Weed Biology\n\n'
            'A significant agricultural weed in many regions. Some populations have evolved herbicide resistance '
            '(ALS inhibitors, PPO inhibitors, glyphosate). Gene flow between *A. hybridus* and herbicide-resistant '
            '*A. palmeri* or *A. tuberculatus* is a concern for resistance management.\n\n'
            '## Key References\n\n'
            '- Stetter & Schmid (2017) Analysis of phylogenetic relationships in *Amaranthus*. *Mol Phylogenet Evol*\n'
            '- Waselkov & Olsen (2014) Population genetics and origin of the grain amaranths. *Am J Bot*\n'
            '- Trucco & Tranel (2011) *Amaranthus*. In: Wild Crop Relatives: Genomic and Breeding Resources'
        ),
    },

    'Amaranthus hypochondriacus': {
        'common_name': 'Prince\'s feather, Alegría',
        'native_range': 'Mexico and Central America',
        'chromosome_number': 32,
        'ploidy': '2n = 2x = 32',
        'economic_importance': (
            'The most widely studied grain amaranth. First species to have a reference genome assembly. '
            'Primary grain amaranth in Mexico (called "alegría" = joy). '
            'Seeds popped, milled, or processed into traditional foods like alegría bars (popped seeds with honey). '
            'Rich in protein, lysine, and squalene. Potential as a functional food ingredient.'
        ),
        'genome_highlights': (
            'First amaranth genome sequenced (Clouse et al., 2016). Reference genome ~403 Mb assembled to 16 pseudochromosomes. '
            'Highly contiguous chromosome-level assembly available. '
            'Key resource for amaranth comparative genomics and functional studies. '
            'Betalain pathway fully characterized. Seed storage protein gene families annotated.'
        ),
        'wiki_content': (
            '## Taxonomy & Classification\n\n'
            '**Amaranthus hypochondriacus** L. is the most extensively studied grain amaranth, '
            'belonging to the family Amaranthaceae, order Caryophyllales. It was the first amaranth '
            'species to have its genome sequenced and serves as the primary reference for the genus.\n\n'
            '## Morphology\n\n'
            'Annual herb, 1-2.5 m tall. Stems erect, stout, often deeply pigmented (red, purple, or green). '
            'Leaves large, ovate to lanceolate, 5-20 cm, often with red or purple coloration. '
            'Inflorescences large, erect, dense, and brightly colored (red, purple, golden). '
            'Seeds small (~1.5 mm), lenticular, white to cream in grain cultivars.\n\n'
            '## Origin & Domestication\n\n'
            'Domesticated in Mexico and Central America approximately 5,000-8,000 years ago. '
            'Sacred crop of the Aztec empire — seeds mixed with blood or honey to form ritual figures (tzoalli). '
            'The Spanish conquest suppressed cultivation, but it survived in rural Mexican communities. '
            'Now experiencing a renaissance as a health food worldwide.\n\n'
            '## Nutritional Profile\n\n'
            '- **Protein**: 15-18% (highest among grain amaranths)\n'
            '- **Lysine**: 5-6% of total protein\n'
            '- **Squalene**: 5-8% of seed oil (highest plant source)\n'
            '- **Starch**: 48-62%, with very small granules (1-3 μm)\n'
            '- **Minerals**: Rich in Ca, Fe, Mg, P, K\n'
            '- **Vitamins**: Good source of folate, riboflavin, vitamin E\n\n'
            '## Genomics\n\n'
            'The first grain amaranth genome was published by Clouse et al. (2016), with ~403 Mb assembled into '
            '16 pseudochromosomes. Multiple improved assemblies are now available. Key findings include:\n'
            '- C4 photosynthesis gene clusters on chromosomes 2 and 5\n'
            '- Betalain biosynthesis pathway genes (CYP76AD1, DODA1) characterized\n'
            '- Seed storage protein genes (11S globulin, amaranthin) mapped\n'
            '- Evidence for paleopolyploidy (ancient WGD shared with beet)\n\n'
            '## Agricultural Significance\n\n'
            'Grown commercially in Mexico, India, Nepal, and China. '
            'In Mexico, traditional "alegría" production is an important cottage industry. '
            'Adaptable to temperate and subtropical climates. Short growing season (90-120 days). '
            'Increasing interest in developed countries as a gluten-free, high-protein pseudocereal.\n\n'
            '## Key References\n\n'
            '- Clouse et al. (2016) The amaranth genome: genome, transcriptome, and physical map assembly. *The Plant Genome*\n'
            '- Lightfoot et al. (2017) Single-molecule sequencing and Hi-C assembly of amaranth. *GigaScience*\n'
            '- Stetter et al. (2017) Genomic and phenotypic evidence for an incomplete domestication of grain amaranth. *Mol Ecol*'
        ),
    },

    'Amaranthus palmeri': {
        'common_name': 'Palmer amaranth, Carelessweed',
        'native_range': 'Southwestern United States and northwestern Mexico (Sonoran Desert region)',
        'chromosome_number': 34,
        'ploidy': '2n = 2x = 34',
        'economic_importance': (
            'One of the most economically damaging agricultural weeds in the United States. '
            'Causes billions of dollars in crop losses annually in cotton, soybean, and corn. '
            'Dioecious species (separate male/female plants) with extraordinary growth rates (up to 5-8 cm/day). '
            'Has evolved resistance to multiple herbicide modes of action (ALS, EPSPS, PPO, HPPD, PSII). '
            'Glyphosate resistance via EPSPS gene amplification is the most extensively studied case.'
        ),
        'genome_highlights': (
            'Genome size ~420-450 Mb. Dioecious with XY sex determination system. '
            'EPSPS gene amplification (up to 160+ copies) is the mechanism for glyphosate resistance. '
            'Extrachromosomal circular DNA (eccDNA) carrying EPSPS copies discovered — a novel resistance mechanism. '
            'Sex-determining region mapped to a ~6 Mb region. Multiple high-quality genome assemblies available.'
        ),
        'wiki_content': (
            '## Taxonomy & Classification\n\n'
            '**Amaranthus palmeri** S. Watson is a dioecious weed species in the family Amaranthaceae. '
            'It belongs to the *Dioecious / Acnida* clade, distinct from the grain amaranth *Hybridus* clade. '
            'Named after botanist Edward Palmer who collected it in Arizona.\n\n'
            '## Morphology\n\n'
            'Annual herb, 0.5-2.5 m tall (up to 3+ m in ideal conditions). Stems erect, smooth, often reddish. '
            'Leaves alternate, ovate to diamond-shaped, with long petioles (often longer than the blade — key ID feature). '
            'Dioecious: male plants have terminal staminate spikes; female plants have elongated pistillate inflorescences '
            'that are conspicuously spiny. Seeds small (~1 mm), dark, glossy.\n\n'
            '## Distribution & Invasive Spread\n\n'
            'Native to the Sonoran Desert region. Originally a minor weed, it has undergone explosive range expansion since '
            'the 1990s, now occurring in 30+ US states and globally. Key factors for invasion:\n'
            '- Exceptional growth rate (C4, up to 5-8 cm/day)\n'
            '- Prolific seed production (200,000-600,000 seeds per female plant)\n'
            '- Dioecious mating system promotes outcrossing and genetic diversity\n'
            '- Multiple herbicide resistance mechanisms\n\n'
            '## Herbicide Resistance\n\n'
            'Palmer amaranth has evolved resistance to **7+ herbicide modes of action**:\n'
            '- **EPSPS inhibitors** (glyphosate): via gene amplification (up to 160 copies)\n'
            '- **ALS inhibitors**: target-site mutations (Trp574Leu, Ser653Asn)\n'
            '- **PPO inhibitors** (fomesafen): ΔG210 codon deletion in PPX2L\n'
            '- **PSII inhibitors** (atrazine): psbA mutation\n'
            '- **HPPD inhibitors**: metabolic resistance\n'
            '- **Dinitroanilines**: tubulin mutations\n'
            '- **2,4-D**: metabolic resistance reported\n\n'
            '## Genomics & EPSPS Amplification\n\n'
            'The glyphosate resistance mechanism in Palmer amaranth is one of the most fascinating in weed science. '
            'EPSPS gene copies are carried on **extrachromosomal circular DNA (eccDNA)** elements that replicate '
            'independently and can be transmitted maternally. This is the first known case of gene amplification '
            'via eccDNA conferring herbicide resistance in a plant.\n\n'
            '**Sex Determination**: XY system with a ~6 Mb sex-determining region. Male-specific region contains '
            'candidate genes for sex determination. This is one of the few well-characterized plant sex chromosome systems.\n\n'
            '## Agricultural Impact\n\n'
            'Estimated to cause >$2 billion annually in crop losses and management costs in the US alone. '
            'Dense infestations can reduce cotton yields by 70-90%, soybean by 60-80%. '
            'Integrated management strategies include cover crops, crop rotation, harvest weed seed control, '
            'and herbicide mixtures with multiple modes of action.\n\n'
            '## Key References\n\n'
            '- Molin et al. (2020) The eccDNA replicon carrying EPSPS amplification in *A. palmeri*. *PNAS*\n'
            '- Montgomery et al. (2020) Sex-specific markers for *A. palmeri*. *J Hered*\n'
            '- Giacomini et al. (2023) High-quality genome assembly of Palmer amaranth. *Plant Direct*'
        ),
    },

    'Amaranthus retroflexus': {
        'common_name': 'Redroot pigweed, Common amaranth',
        'native_range': 'Central and eastern North America',
        'chromosome_number': 34,
        'ploidy': '2n = 2x = 34',
        'economic_importance': (
            'One of the most cosmopolitan weeds globally. Found on all continents except Antarctica. '
            'Agricultural weed in many cropping systems. Also consumed as a leafy vegetable in some cultures. '
            'Contains oxalates and nitrates that can be toxic to livestock at high levels.'
        ),
        'genome_highlights': (
            'Genome size ~450 Mb. Diploid (2n=34). '
            'Monoecious species. Less genomic resources compared to A. palmeri and A. hypochondriacus. '
            'Herbicide resistance (ALS, triazines) evolved in multiple populations worldwide.'
        ),
        'wiki_content': (
            '## Taxonomy & Classification\n\n'
            '**Amaranthus retroflexus** L. is one of the most widespread *Amaranthus* species globally, '
            'belonging to the family Amaranthaceae. The specific epithet "retroflexus" refers to the '
            'reflexed (curved backward) tepals of the flower.\n\n'
            '## Morphology\n\n'
            'Annual herb, 0.3-2 m tall. Stems erect, pubescent (hairy — key ID feature), often with a reddish root '
            '(hence "redroot pigweed"). Leaves ovate to rhomboid, 3-15 cm, dull green. '
            'Inflorescences terminal and axillary, dense, erect, green to reddish, stiff and bristly. '
            'Seeds small (~1 mm), dark reddish-brown to black, lenticular.\n\n'
            '## Distribution\n\n'
            'Originally native to central-eastern North America. Now one of the most widespread annual weeds globally, '
            'found in agricultural fields, gardens, roadsides, and waste ground on every inhabited continent. '
            'Thrives in warm-season cropping systems.\n\n'
            '## Ecology & Biology\n\n'
            '- Monoecious (male and female flowers on same plant)\n'
            '- Prolific seed producer (100,000-230,000 seeds/plant)\n'
            '- Seed longevity up to 40 years in soil\n'
            '- C4 photosynthesis for competitive advantage in warm conditions\n'
            '- Germination triggered by light and temperature fluctuations\n\n'
            '## Ethnobotanical Uses\n\n'
            'Despite its weed status, consumed as a pot herb and vegetable in many cultures. '
            'Young leaves and stems are nutritious but should be consumed in moderation due to oxalates. '
            'Seeds can be harvested and ground into flour. Traditional medicinal uses include treatment of '
            'diarrhea and excessive menstruation in folk medicine.\n\n'
            '## Genomics\n\n'
            'Diploid with 2n = 2x = 34 chromosomes. Genome size approximately 450 Mb. '
            'Genome assembly recently published. Has evolved resistance to ALS-inhibiting herbicides '
            'and triazine herbicides in agricultural populations worldwide. '
            'Less genomic resources than *A. palmeri* but comparative studies ongoing.\n\n'
            '## Key References\n\n'
            '- Costea et al. (2004) Delimitation of *Amaranthus cruentus* and *A. caudatus* using micromorphology. *Can J Bot*\n'
            '- Steckel (2007) The dioecious Amaranthus spp.: biology and management. *Weed Technol*\n'
            '- Heap (2024) International Survey of Herbicide Resistant Weeds. www.weedscience.org'
        ),
    },

    'Amaranthus tricolor': {
        'common_name': 'Edible amaranth, Chinese spinach, Joseph\'s coat',
        'native_range': 'South and Southeast Asia',
        'chromosome_number': 34,
        'ploidy': '2n = 2x = 34',
        'economic_importance': (
            'The most important vegetable amaranth species globally. Widely cultivated throughout South and East Asia, '
            'Africa, and the Caribbean. Young leaves and stems are a popular leafy vegetable, '
            'often sold in Asian markets as "Chinese spinach" (xiàncài 苋菜). '
            'Ornamental cultivars with brightly colored leaves (red, yellow, green combinations) are popular worldwide.'
        ),
        'genome_highlights': (
            'Genome size ~470 Mb. Diploid (2n=34). '
            'High-quality chromosome-level assembly (GCF_026212465.1) available with 32,000+ annotated genes. '
            'Betalain pigment genes extensively studied for the vivid leaf coloration. '
            'Key genomic resources for vegetable amaranth breeding.'
        ),
        'wiki_content': (
            '## Taxonomy & Classification\n\n'
            '**Amaranthus tricolor** L. is the premier vegetable amaranth species, classified in the family Amaranthaceae. '
            'The name "tricolor" reflects the characteristic three-colored leaf pattern of ornamental cultivars. '
            'Belongs to a distinct clade from the grain amaranths.\n\n'
            '## Morphology\n\n'
            'Annual herb, 0.3-1.5 m tall. Stems erect, succulent, branching. '
            'Leaves ovate to lanceolate, 4-12 cm, often brilliantly colored in ornamental types: '
            'combinations of green, red, yellow, and purple. Vegetable cultivars typically have large, '
            'tender, green or reddish leaves. Inflorescences axillary, short, inconspicuous compared to grain types. '
            'Seeds very small (<1 mm), black, shiny.\n\n'
            '## Origin & Distribution\n\n'
            'Native to South and Southeast Asia. Domesticated independently from grain amaranths. '
            'Cultivated in China for over 2,000 years (苋菜, xiàncài). '
            'Now grown throughout tropical and subtropical Asia, Africa, Caribbean, and Pacific Islands. '
            'Ornamental cultivars popular worldwide.\n\n'
            '## Nutritional Profile\n\n'
            '- **Protein**: 3-5% (fresh leaf basis), up to 25% dry weight\n'
            '- **Vitamin A**: 5,000-8,000 IU per 100g (as beta-carotene)\n'
            '- **Vitamin C**: 40-80 mg per 100g\n'
            '- **Iron**: 2-4 mg per 100g (one of the richest leafy sources)\n'
            '- **Calcium**: 200-400 mg per 100g\n'
            '- **Folate**: Excellent source\n'
            '- **Betalains**: Powerful antioxidants (in red-leaved cultivars)\n\n'
            '## Genomics\n\n'
            'Diploid with 2n = 2x = 34 chromosomes. Genome size ~470 Mb. '
            'Chromosome-level genome assembly (GCF_026212465.1, Amaranthus tricolor, taxon 55667) with 32,000+ annotated genes. '
            'Key research areas include betalain biosynthesis regulation, leaf color determination, '
            'heat and drought tolerance mechanisms, and nutrient accumulation pathways.\n\n'
            '## Betalain Pigments\n\n'
            '*A. tricolor* is a model for betalain pigment research. Betalains include:\n'
            '- **Betacyanins** (red-violet): amaranthin, betanin\n'
            '- **Betaxanthins** (yellow): vulgaxanthin\n'
            'Key biosynthesis genes: CYP76AD1 (tyrosine hydroxylase), DODA1 (DOPA extradiol dioxygenase), '
            'cDOPA5GT (glucosyltransferase). These pigments have antioxidant, anti-inflammatory, and anti-cancer properties.\n\n'
            '## Agricultural Significance\n\n'
            'Harvested as a leafy vegetable 3-6 weeks after sowing. Multiple harvests possible. '
            'Tolerant to heat, humidity, and heavy rainfall. Critical vegetable crop for tropical smallholders. '
            'Short growth cycle makes it ideal for intercropping and urban agriculture.\n\n'
            '## Key References\n\n'
            '- Ma et al. (2023) Chromosome-level genome of *A. tricolor*. *Scientific Data*\n'
            '- Shukla et al. (2018) Genetic diversity in vegetable amaranth. *Genet Resour Crop Evol*\n'
            '- Polturak & Aharoni (2018) "La Vie en Rose": Biosynthesis of betalain pigments. *Mol Plant*'
        ),
    },

    'Amaranthus tuberculatus': {
        'common_name': 'Waterhemp, Tall waterhemp',
        'native_range': 'Central North America (Mississippi River basin, Great Plains)',
        'chromosome_number': 32,
        'ploidy': '2n = 2x = 32',
        'economic_importance': (
            'Second most problematic herbicide-resistant weed in the US after A. palmeri. '
            'Dioecious species with extensive herbicide resistance evolution. '
            'Major weed in corn-soybean rotations in the US Midwest. '
            'Has evolved resistance to 7+ herbicide sites of action, often stacking multiple resistances.'
        ),
        'genome_highlights': (
            'Genome size ~450 Mb. Dioecious with sex chromosomes. '
            'Complex population genetics due to obligate outcrossing. '
            'Herbicide resistance alleles spread rapidly through pollen flow. '
            'Multiple genome assemblies available. Phylogenetically distinct from A. palmeri despite convergent evolution of resistance.'
        ),
        'wiki_content': (
            '## Taxonomy & Classification\n\n'
            '**Amaranthus tuberculatus** (Moq.) J.D. Sauer is a dioecious, native North American weed. '
            'Previously classified as *Amaranthus rudis* (now synonymized). Belongs to the *Dioecious/Acnida* clade '
            'alongside *A. palmeri* and *A. arenicola*.\n\n'
            '## Morphology\n\n'
            'Annual herb, 0.5-3 m tall. Stems erect, smooth (glabrous), green to reddish. '
            'Leaves lanceolate to narrowly ovate, 5-15 cm, typically glossy. '
            'Distinguished from *A. palmeri* by shorter petioles (shorter than blade) and narrower leaves. '
            'Dioecious: male and female flowers on separate plants. Seeds small (~1 mm), dark, lens-shaped.\n\n'
            '## Distribution & Ecology\n\n'
            'Native to riparian habitats in the central United States, especially floodplains and riverbanks. '
            'Has expanded from these natural habitats into row-crop agricultural systems since the 1950s. '
            'Now a dominant weed in corn and soybean fields across the US Midwest.\n\n'
            '## Herbicide Resistance\n\n'
            'Waterhemp has independently evolved resistance to multiple herbicide classes:\n'
            '- **ALS inhibitors**: Target-site mutations (Trp574Leu most common)\n'
            '- **EPSPS inhibitors** (glyphosate): EPSPS gene amplification and target-site mutation (Pro106Ser)\n'
            '- **PPO inhibitors**: ΔG210 deletion in PPX2L\n'
            '- **PSII inhibitors** (atrazine): enhanced metabolism (GST-mediated)\n'
            '- **HPPD inhibitors**: metabolic resistance\n'
            '- **Synthetic auxins** (2,4-D, dicamba): reported in some populations\n'
            '- **Very Long Chain Fatty Acid inhibitors**: metabolic resistance\n\n'
            'Populations with resistance to 4-6 herbicide modes of action simultaneously are documented.\n\n'
            '## Genomics\n\n'
            'Diploid with 2n = 2x = 32 chromosomes. Genome size ~450 Mb. Obligate outcrosser due to dioecy, '
            'resulting in very high genetic diversity within populations (heterozygosity). '
            'Sex determination linked to a specific chromosomal region, distinct from but analogous to *A. palmeri*. '
            'Genome studies reveal extensive structural variation between populations.\n\n'
            '## Agricultural Impact\n\n'
            'One of the top 3 most problematic weeds in US corn-soybean production. '
            'Late emergence (May-August) makes it difficult to target with pre-emergence herbicides. '
            'Prolific seed production (>250,000 seeds/plant). '
            'Seed dormancy and protracted emergence complicate management.\n\n'
            '## Key References\n\n'
            '- Kreiner et al. (2022) Population genomics of herbicide resistance in *A. tuberculatus*. *Mol Ecol*\n'
            '- Tranel et al. (2021) Herbicide resistances in *Amaranthus tuberculatus*: a call for new options. *J Agric Food Chem*\n'
            '- Ravet et al. (2018) The power of genomics for weed biology. *Pest Manag Sci*'
        ),
    },
}


class Command(BaseCommand):
    help = 'Populate wiki content for all Amaranthus species in AmaranthusDB'

    def handle(self, *args, **options):
        updated = 0
        for species_name, data in WIKI_DATA.items():
            try:
                sp = Species.objects.get(name=species_name)
            except Species.DoesNotExist:
                self.stdout.write(self.style.WARNING(f'  Species not found: {species_name}'))
                continue

            sp.wiki_content = data.get('wiki_content', '')
            sp.native_range = data.get('native_range', '')
            sp.economic_importance = data.get('economic_importance', '')
            sp.genome_highlights = data.get('genome_highlights', '')
            if data.get('common_name'):
                sp.common_name = data['common_name']
            if data.get('chromosome_number'):
                sp.chromosome_number = data['chromosome_number']
            if data.get('ploidy'):
                sp.ploidy = data['ploidy']
            sp.save()
            updated += 1
            self.stdout.write(self.style.SUCCESS(f'  {species_name}: wiki updated'))

        self.stdout.write(self.style.SUCCESS(f'\nDone — {updated} species updated.'))
