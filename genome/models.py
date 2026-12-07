from django.db import models


# ---------------------------------------------------------------------------
# Organism & Assembly
# ---------------------------------------------------------------------------

class Species(models.Model):
    name = models.CharField(max_length=200, unique=True, db_index=True)
    common_name = models.CharField(max_length=200, blank=True, default='')
    family = models.CharField(max_length=100, default='Amaranthaceae')
    order = models.CharField(max_length=100, default='Caryophyllales')
    clade = models.CharField(max_length=100, default='Eudicots')
    taxonomy_id = models.CharField(max_length=50, blank=True, default='', db_index=True)
    description = models.TextField(blank=True, default='')
    image_url = models.CharField(max_length=500, blank=True, default='')
    ploidy = models.CharField(max_length=50, blank=True, default='')
    chromosome_number = models.IntegerField(blank=True, null=True)
    wiki_content = models.TextField(blank=True, default='', help_text='Markdown-formatted species wiki page')
    native_range = models.CharField(max_length=500, blank=True, default='')
    economic_importance = models.TextField(blank=True, default='')
    genome_highlights = models.TextField(blank=True, default='')

    class Meta:
        ordering = ['name']
        verbose_name_plural = 'Species'

    def __str__(self):
        return self.name


class GenomeAssembly(models.Model):
    DUAL_SOURCE_ACCESSIONS = {
        'GCA_977020195.1': [
            {
                'label': 'EMBL-ENA',
                'url': 'https://www.ebi.ac.uk/ena/browser/view/GCA_977020195.1',
            },
            {
                'label': 'NCBI',
                'url': 'https://www.ncbi.nlm.nih.gov/datasets/genome/GCA_977020195.1/',
            },
        ],
    }

    LAB_GENERATED_ACCESSIONS = {
        'AMAAK_HAP1_LAB',  # Amaranthus acanthochiton hap1
        'AMAAK_HAP2_LAB',  # Amaranthus acanthochiton hap2
        'AMAAR_HAP1_LAB',  # Amaranthus arenicola hap1
        'AMAAR_HAP2_LAB',  # Amaranthus arenicola hap2
        'AMAFD_HAP1_LAB',  # Amaranthus floridanus hap1
        'AMAFD_HAP2_LAB',  # Amaranthus floridanus hap2
        'AMASP_HAP1_LAB',  # Amaranthus spinosus hap1
        'AMASP_HAP2_LAB',  # Amaranthus spinosus hap2
        'GCA_048406975.1',  # Amaranthus hybridus ASM4840697v1
        'GCA_051827135.1',  # Amaranthus retroflexus v01
        'GCA_051800445.1',  # Amaranthus_palmeri.hap1.genome.v01
        'GCA_051800465.1',  # Amaranthus_palmeri.hap2.genome.v01
        'GCA_054443085.1',  # Amaranthus_tuberculatus.hap1.v01
        'GCA_054443075.1',  # Amaranthus_tuberculatus.hap2.v01
        # Montgomery et al. (2020) Tranel Lab assemblies hosted by CoGe.
        'COGE_56882',
        'COGE_56678',
        'COGE_57896',
        'COGE_57427',
        'COGE_57429',
        'COGE_55760',
    }

    DISPLAY_NAMES_BY_ACCESSION = {
        'AMAAK_HAP1_LAB': 'AMAAk hap1',
        'AMAAK_HAP2_LAB': 'AMAAk hap2',
        'AMAAR_HAP1_LAB': 'AMAAR hap1',
        'AMAAR_HAP2_LAB': 'AMAAR hap2',
        'AMAFD_HAP1_LAB': 'AMAFD hap1',
        'AMAFD_HAP2_LAB': 'AMAFD hap2',
        'AMASP_HAP1_LAB': 'AMASP hap1',
        'AMASP_HAP2_LAB': 'AMASP hap2',
    }

    ASSEMBLY_LEVEL_CHOICES = [
        ('chromosome', 'Chromosome'),
        ('scaffold', 'Scaffold'),
        ('contig', 'Contig'),
        ('complete', 'Complete Genome'),
    ]
    species = models.ForeignKey(Species, on_delete=models.CASCADE, related_name='assemblies')
    assembly_name = models.CharField(max_length=200)
    assembly_accession = models.CharField(max_length=100, blank=True, default='', db_index=True)
    assembly_level = models.CharField(max_length=50, choices=ASSEMBLY_LEVEL_CHOICES, default='chromosome')
    genome_size_mb = models.FloatField(blank=True, null=True)
    gc_content = models.FloatField(blank=True, null=True)
    num_chromosomes = models.IntegerField(blank=True, null=True)
    num_scaffolds = models.IntegerField(blank=True, null=True)
    scaffold_n50 = models.BigIntegerField(blank=True, null=True)
    contig_n50 = models.BigIntegerField(blank=True, null=True)
    num_genes = models.IntegerField(blank=True, null=True)
    num_proteins = models.IntegerField(blank=True, null=True)
    busco_complete = models.FloatField(blank=True, null=True)
    annotation_source = models.CharField(max_length=200, blank=True, default='')
    submitter = models.CharField(max_length=300, blank=True, default='')
    release_date = models.DateField(blank=True, null=True)
    fasta_url = models.CharField(max_length=500, blank=True, default='')
    gff3_url = models.CharField(max_length=500, blank=True, default='')
    source_url = models.CharField(max_length=500, blank=True, default='')
    is_reference = models.BooleanField(default=False)
    notes = models.TextField(blank=True, default='')
    local_fasta_path = models.CharField(max_length=500, blank=True, default='',
                                        help_text='Absolute path to indexed FASTA (.fai) on server')
    local_gff3_path = models.CharField(max_length=500, blank=True, default='',
                                       help_text='Absolute path to GFF3 on server')
    feature_id_suffix = models.CharField(
        max_length=30, blank=True, default='',
        help_text=(
            'Appended to every gene/transcript ID from this assembly\'s GFF3 (e.g. "_hap2"). '
            'Needed when two assemblies (typically haplotypes) reuse the same source IDs, because '
            'gene and transcript IDs are global primary keys. The original ID is kept in Gene.locus_tag.'
        ),
    )

    class Meta:
        ordering = ['species__name', 'assembly_name']
        verbose_name_plural = 'Genome assemblies'

    def __str__(self):
        return self.full_display_name

    def namespaced_feature_id(self, source_id):
        """Map an ID as written in this assembly's source files to the ID stored in the database."""
        if not source_id or not self.feature_id_suffix or source_id.endswith(self.feature_id_suffix):
            return source_id
        return f'{source_id}{self.feature_id_suffix}'

    @property
    def display_name(self):
        return self.DISPLAY_NAMES_BY_ACCESSION.get(
            self.assembly_accession,
            self.assembly_name,
        )

    @property
    def species_label(self):
        """Abbreviated scientific name used where an assembly is identified."""
        name_parts = self.species.name.split(maxsplit=1)
        if len(name_parts) == 2:
            return f'{name_parts[0][0]}. {name_parts[1]}'
        return self.species.name

    @property
    def full_display_name(self):
        return f'{self.species_label}: {self.display_name}'

    @property
    def is_lab_generated(self):
        return self.assembly_accession in self.LAB_GENERATED_ACCESSIONS

    @property
    def source_label(self):
        if 'ebi.ac.uk/ena' in self.source_url:
            return 'EMBL-ENA'
        if 'genomevolution.org/coge' in self.source_url.lower():
            return 'CoGe'
        if self.source_url:
            return 'NCBI'
        return ''

    @property
    def source_links(self):
        if self.assembly_accession in self.DUAL_SOURCE_ACCESSIONS:
            return self.DUAL_SOURCE_ACCESSIONS[self.assembly_accession]
        if self.source_url:
            return [{'label': self.source_label, 'url': self.source_url}]
        return []


class Chromosome(models.Model):
    assembly = models.ForeignKey(GenomeAssembly, on_delete=models.CASCADE, related_name='chromosomes')
    name = models.CharField(max_length=100)
    refseq_accession = models.CharField(max_length=100, blank=True, default='',
                                        help_text='e.g. NC_058608.1')
    length = models.BigIntegerField(default=0)
    gc_content = models.FloatField(blank=True, null=True)
    num_genes = models.IntegerField(blank=True, null=True)
    seq_role = models.CharField(max_length=50, default='assembled-molecule',
                                help_text='assembled-molecule, unlocalized-scaffold, unplaced-scaffold')

    class Meta:
        ordering = ['assembly', 'name']
        unique_together = [('assembly', 'name')]

    def __str__(self):
        return f"{self.assembly.species.name} {self.name}"


# ---------------------------------------------------------------------------
# Gene model hierarchy: Gene → Transcript → CDS/Exon
# Maps directly to NCBI GFF3 structure.
# ---------------------------------------------------------------------------

class Gene(models.Model):
    STRAND_CHOICES = [('+', '+'), ('-', '-')]

    gene_id = models.CharField(max_length=100, primary_key=True)
    assembly = models.ForeignKey(GenomeAssembly, on_delete=models.CASCADE, related_name='genes')
    chromosome = models.ForeignKey(Chromosome, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='genes_on_chr')
    symbol = models.CharField(max_length=100, blank=True, default='', db_index=True)
    name = models.CharField(max_length=500, blank=True, default='')
    gene_type = models.CharField(max_length=100, default='protein_coding', db_index=True)
    start = models.BigIntegerField()
    end = models.BigIntegerField()
    strand = models.CharField(max_length=1, choices=STRAND_CHOICES, default='+')
    description = models.TextField(blank=True, default='')
    locus_tag = models.CharField(max_length=100, blank=True, default='', db_index=True)
    ncbi_gene_id = models.CharField(max_length=50, blank=True, default='',
                                    help_text='NCBI GeneID from Dbxref')
    source = models.CharField(max_length=100, blank=True, default='',
                              help_text='GFF3 source column, e.g. Gnomon, BestRefSeq')
    orthogroup = models.ForeignKey('Orthogroup', on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='genes',
                                   help_text='OrthoFinder orthogroup (gene family) this gene belongs to')

    class Meta:
        ordering = ['assembly', 'chromosome', 'start']
        indexes = [
            models.Index(fields=['assembly', 'chromosome', 'start', 'end']),
            models.Index(fields=['symbol']),
            models.Index(fields=['gene_type']),
            models.Index(fields=['locus_tag']),
            models.Index(fields=['ncbi_gene_id']),
        ]

    def __str__(self):
        return f"{self.gene_id} ({self.symbol})" if self.symbol else self.gene_id


class Transcript(models.Model):
    transcript_id = models.CharField(max_length=100, primary_key=True)
    gene = models.ForeignKey(Gene, on_delete=models.CASCADE, related_name='transcripts')
    name = models.CharField(max_length=500, blank=True, default='')
    transcript_type = models.CharField(max_length=100, default='mRNA',
                                       help_text='mRNA, tRNA, rRNA, ncRNA, etc.')
    start = models.BigIntegerField()
    end = models.BigIntegerField()
    strand = models.CharField(max_length=1, default='+')
    refseq_mrna = models.CharField(max_length=100, blank=True, default='',
                                   help_text='e.g. XM_054725123.1')
    is_primary = models.BooleanField(default=False,
                                     help_text='Primary/representative transcript for this gene')

    class Meta:
        ordering = ['gene', 'start']
        indexes = [
            models.Index(fields=['gene']),
            models.Index(fields=['transcript_type']),
        ]

    def __str__(self):
        return self.transcript_id


class Exon(models.Model):
    # Normally an exon belongs to a transcript. Some published annotations (e.g. NCBI RefSeq pseudogenes)
    # attach exons directly to the gene with no transcript; those rows have transcript empty and gene set.
    transcript = models.ForeignKey(Transcript, on_delete=models.CASCADE, related_name='exons', null=True, blank=True)
    gene = models.ForeignKey(Gene, on_delete=models.CASCADE, related_name='direct_exons', null=True, blank=True,
                             help_text='Set only for exons the annotation attaches directly to a gene (no transcript)')
    start = models.BigIntegerField()
    end = models.BigIntegerField()
    exon_number = models.IntegerField(default=1)
    phase = models.IntegerField(default=0, help_text='Reading frame phase 0/1/2')

    class Meta:
        ordering = ['transcript', 'exon_number']

    def __str__(self):
        return f"{self.transcript_id} exon {self.exon_number}"


class CDS(models.Model):
    transcript = models.ForeignKey(Transcript, on_delete=models.CASCADE, related_name='cds_regions')
    start = models.BigIntegerField()
    end = models.BigIntegerField()
    phase = models.IntegerField(default=0)
    protein_accession = models.CharField(max_length=100, blank=True, default='',
                                         help_text='e.g. XP_054581098.1')

    class Meta:
        ordering = ['transcript', 'start']
        verbose_name = 'CDS'
        verbose_name_plural = 'CDS regions'

    def __str__(self):
        return f"{self.transcript_id} CDS {self.start}-{self.end}"


# ---------------------------------------------------------------------------
# Functional annotation — one row per annotation hit per gene.
# Replaces the flat go_terms/kegg_id/pfam_ids text fields.
# ---------------------------------------------------------------------------

class FunctionalAnnotation(models.Model):
    SOURCE_CHOICES = [
        ('GO', 'Gene Ontology'),
        ('KEGG', 'KEGG Pathway'),
        ('InterPro', 'InterPro'),
        ('Pfam', 'Pfam'),
        ('NCBI', 'NCBI Dbxref'),
        ('UniProt', 'UniProt'),
        ('EC', 'Enzyme Commission'),
        ('other', 'Other'),
    ]
    gene = models.ForeignKey(Gene, on_delete=models.CASCADE, related_name='annotations')
    source = models.CharField(max_length=100, choices=SOURCE_CHOICES, default='other')
    accession = models.CharField(max_length=200, db_index=True)
    description = models.TextField(blank=True, default='')
    e_value = models.FloatField(blank=True, null=True)

    class Meta:
        ordering = ['gene', 'source']
        indexes = [
            models.Index(fields=['source', 'accession']),
        ]
        unique_together = [('gene', 'source', 'accession')]

    def __str__(self):
        return f"{self.gene_id} - {self.source}:{self.accession}"


# ---------------------------------------------------------------------------
# Cross-references between genes: orthologs, paralogs, synteny blocks.
# ---------------------------------------------------------------------------

class Orthogroup(models.Model):
    """An OrthoFinder orthogroup (gene family) across the annotated assemblies.

    Genes OrthoFinder could not assign get their own single-gene orthogroup (assigned=False).
    Only raw counts are stored; pangenome categories (core/soft-core/shell/private) are derived
    from n_assemblies / n_species when displayed, so thresholds can change without re-importing.
    """
    og_id = models.CharField(max_length=30, primary_key=True)
    n_genes = models.IntegerField()
    n_assemblies = models.IntegerField(db_index=True)
    n_species = models.IntegerField(db_index=True)
    gene_counts = models.JSONField(default=dict, help_text='{assembly_id: number of genes}')
    assigned = models.BooleanField(default=True, help_text='False for OrthoFinder unassigned single genes')
    method = models.CharField(max_length=100, blank=True, default='')

    class Meta:
        ordering = ['og_id']

    def __str__(self):
        return self.og_id


class GeneOrtholog(models.Model):
    RELATION_CHOICES = [
        ('ortholog_one2one', '1:1 Ortholog'),
        ('ortholog_one2many', '1:many Ortholog'),
        ('ortholog_many2many', 'many:many Ortholog'),
        ('paralog', 'Paralog'),
        ('syntelog', 'Syntelog'),
    ]
    gene_a = models.ForeignKey(Gene, on_delete=models.CASCADE, related_name='orthologs_as_a')
    gene_b = models.ForeignKey(Gene, on_delete=models.CASCADE, related_name='orthologs_as_b')
    relation = models.CharField(max_length=50, choices=RELATION_CHOICES)
    orthogroup = models.CharField(max_length=100, blank=True, default='')
    identity_pct = models.FloatField(blank=True, null=True)
    method = models.CharField(max_length=100, blank=True, default='',
                              help_text='OrthoFinder, InParanoid, etc.')

    class Meta:
        unique_together = [('gene_a', 'gene_b', 'relation')]
        indexes = [
            models.Index(fields=['orthogroup']),
        ]

    def __str__(self):
        return f"{self.gene_a_id} <-> {self.gene_b_id} ({self.relation})"


# ---------------------------------------------------------------------------
# Expression summary (optional, for pre-computed expression data).
# ---------------------------------------------------------------------------

class ExpressionSample(models.Model):
    SAMPLE_TYPE_CHOICES = [('raw', 'Raw counts'), ('de', 'Differential expression')]
    name = models.CharField(max_length=200, unique=True)
    species = models.ForeignKey(Species, on_delete=models.CASCADE, related_name='expression_samples')
    tissue = models.CharField(max_length=200, blank=True, default='')
    condition = models.CharField(max_length=300, blank=True, default='')
    sra_accession = models.CharField(max_length=50, blank=True, default='')
    description = models.TextField(blank=True, default='')
    sample_type = models.CharField(max_length=20, choices=SAMPLE_TYPE_CHOICES, default='raw')
    assembly = models.ForeignKey('GenomeAssembly', on_delete=models.SET_NULL,
                                 null=True, blank=True, related_name='expression_samples')

    def __str__(self):
        return self.name


# ---------------------------------------------------------------------------
# QTL / GWAS loci
# ---------------------------------------------------------------------------

class QTL(models.Model):
    RECORD_TYPE_CHOICES = [
        ('QTL', 'QTL / mapped locus'),
        ('GWAS', 'GWAS association'),
        ('BSA', 'Bulk-segregant locus'),
        ('Mendelian', 'Mendelian locus'),
        ('Sex-linked', 'Sex-linked region'),
        ('Resistance gene', 'Resistance-gene locus'),
        ('Other', 'Other locus'),
    ]
    TRAIT_CATEGORY_CHOICES = [
        ('yield',       'Yield / Biomass'),
        ('quality',     'Grain / Fruit Quality'),
        ('resistance',  'Disease / Pest Resistance'),
        ('morphology',  'Plant Morphology'),
        ('flowering',   'Flowering / Maturity'),
        ('abiotic',     'Abiotic Stress Tolerance'),
        ('other',       'Other'),
    ]
    name            = models.CharField(max_length=200, db_index=True)
    record_type     = models.CharField(max_length=30, choices=RECORD_TYPE_CHOICES,
                                       default='QTL', db_index=True)
    trait           = models.CharField(max_length=300, blank=True, default='')
    species_label   = models.CharField(max_length=200, blank=True, default='', db_index=True,
                                       help_text='Species or panel label reported by the source')
    trait_category  = models.CharField(max_length=50, choices=TRAIT_CATEGORY_CHOICES,
                                       default='other', db_index=True)
    assembly        = models.ForeignKey(GenomeAssembly, on_delete=models.SET_NULL,
                                       null=True, blank=True, related_name='qtls')
    chromosome      = models.ForeignKey('Chromosome', on_delete=models.SET_NULL,
                                       null=True, blank=True, related_name='qtls')
    chromosome_label = models.CharField(max_length=100, blank=True, default='',
                                        help_text='Chromosome/linkage-group label reported by the source')
    start           = models.BigIntegerField(null=True, blank=True)
    end             = models.BigIntegerField(null=True, blank=True)
    peak_marker     = models.CharField(max_length=200, blank=True, default='')
    lod_score       = models.FloatField(null=True, blank=True)
    r2_pve          = models.FloatField(null=True, blank=True,
                                        help_text='Phenotypic variance explained (%)')
    flanking_markers = models.CharField(max_length=500, blank=True, default='')
    candidate_genes  = models.TextField(blank=True, default='',
                                        help_text='Semicolon-separated gene IDs')
    references      = models.TextField(blank=True, default='',
                                       help_text='DOI / PMIDs, semicolon-separated')
    notes           = models.TextField(blank=True, default='')
    # Further published fields from AmaranthQTLdb, stored as given.
    reference_genome = models.CharField(max_length=200, blank=True, default='',
                                        help_text='Genome version the published coordinates refer to')
    peak_bp         = models.BigIntegerField(null=True, blank=True)
    position_cm     = models.CharField(max_length=60, blank=True, default='', help_text='Genetic position or interval (cM), as published')
    p_value         = models.FloatField(null=True, blank=True)
    additive_effect = models.CharField(max_length=100, blank=True, default='')
    dominance_effect = models.CharField(max_length=100, blank=True, default='')
    population      = models.CharField(max_length=300, blank=True, default='')
    environment     = models.CharField(max_length=200, blank=True, default='')
    method          = models.CharField(max_length=300, blank=True, default='')
    study_id        = models.CharField(max_length=100, blank=True, default='')
    trait_original  = models.CharField(max_length=300, blank=True, default='', help_text='Trait wording in the source paper')
    # Provenance fields make externally curated records reproducible and allow
    # repeated imports without creating duplicates.
    source_database = models.CharField(max_length=100, blank=True, default='', db_index=True)
    source_record_id = models.CharField(max_length=200, blank=True, default='', db_index=True)
    source_url      = models.URLField(blank=True, default='')

    class Meta:
        ordering = ['trait_category', 'name']

    def __str__(self):
        return f"{self.name} ({self.trait})"


class GeneExpression(models.Model):
    gene = models.ForeignKey(Gene, on_delete=models.CASCADE, related_name='expression')
    sample = models.ForeignKey(ExpressionSample, on_delete=models.CASCADE, related_name='values')
    tpm = models.FloatField(help_text='Transcripts per million')
    fpkm = models.FloatField(blank=True, null=True)

    class Meta:
        unique_together = [('gene', 'sample')]
        indexes = [
            models.Index(fields=['gene', 'sample']),
        ]

    def __str__(self):
        return f"{self.gene_id} @ {self.sample.name}: {self.tpm} TPM"


# ---------------------------------------------------------------------------
# Germplasm / Passport accessions
# ---------------------------------------------------------------------------

class GermplasmAccession(models.Model):
    accession_id    = models.CharField(max_length=100, unique=True, db_index=True,
                                        help_text='e.g. PI 477913')
    accession_name  = models.CharField(max_length=300, db_index=True,
                                        help_text='Cultivar / common name')
    species         = models.ForeignKey(Species, on_delete=models.CASCADE,
                                        related_name='germplasm', null=True, blank=True)
    species_name    = models.CharField(max_length=200, blank=True, default='',
                                        help_text='Raw species string from source')
    institution     = models.CharField(max_length=500, blank=True, default='')
    country         = models.CharField(max_length=200, blank=True, default='', db_index=True)
    state_region    = models.CharField(max_length=300, blank=True, default='')
    collection_type = models.CharField(max_length=200, blank=True, default='')
    grain_color     = models.CharField(max_length=100, blank=True, default='')
    plant_type      = models.CharField(max_length=100, blank=True, default='',
                                        help_text='Grain, Vegetable, Ornamental, Weed')
    grain_yield     = models.CharField(max_length=100, blank=True, default='',
                                        help_text='Yield potential kg/ha')
    protein_pct     = models.CharField(max_length=50, blank=True, default='',
                                        help_text='Protein content %')
    key_trait       = models.TextField(blank=True, default='')
    pedigree        = models.TextField(blank=True, default='')
    molecular_data  = models.CharField(max_length=500, blank=True, default='')
    reference       = models.TextField(blank=True, default='')
    notes           = models.TextField(blank=True, default='')

    class Meta:
        ordering = ['accession_id']
        indexes = [
            models.Index(fields=['country']),
            models.Index(fields=['accession_name']),
        ]

    def __str__(self):
        return f"{self.accession_id} — {self.accession_name}"


class PCRMarker(models.Model):
    """Named PCR primers (RAPD/ISSR/SSR/gene-specific) loaded from published literature."""
    marker_name     = models.CharField(max_length=200, db_index=True)
    marker_type     = models.CharField(max_length=50, blank=True, default='')
    sequence_fwd    = models.CharField(max_length=400, blank=True, default='')
    sequence_rev    = models.CharField(max_length=400, blank=True, default='')
    annealing_temp  = models.CharField(max_length=50, blank=True, default='')
    band_size_range = models.CharField(max_length=100, blank=True, default='')
    pic_polymorphism= models.CharField(max_length=200, blank=True, default='')
    study_country   = models.CharField(max_length=200, blank=True, default='')
    key_finding     = models.TextField(blank=True, default='')
    reference       = models.TextField(blank=True, default='')

    class Meta:
        ordering = ['marker_type', 'marker_name']

    def __str__(self):
        return f"{self.marker_type}: {self.marker_name}"


class ExpressionIdMapping(models.Model):
    """Link from a gene ID used in a published expression study to a gene in an AmaranthusDB assembly.

    The study's own IDs and values are never changed; this table only records how each study ID
    corresponds to a database gene, how close the match is, and how it was made.
    """
    TIER_CHOICES = [
        ('one_to_one', '1:1 match'),
        ('partial', 'Partial match'),
    ]
    study = models.CharField(max_length=40, db_index=True, help_text='Expression dataset key, e.g. GSE243128')
    study_gene_id = models.CharField(max_length=100)
    gene = models.ForeignKey('Gene', on_delete=models.CASCADE, related_name='expression_id_mappings')
    tier = models.CharField(max_length=20, choices=TIER_CHOICES)
    percent_identity = models.FloatField()
    coverage_study = models.FloatField(help_text='Fraction of the study protein covered by the alignment')
    coverage_mapped = models.FloatField(help_text='Fraction of the mapped protein covered by the alignment')
    method = models.CharField(max_length=300)

    class Meta:
        unique_together = ('study', 'study_gene_id')

    def __str__(self):
        return f'{self.study}:{self.study_gene_id} -> {self.gene_id} ({self.tier})'


class GOTerm(models.Model):
    """Gene Ontology term names (reference vocabulary from go-basic.obo), used to name and search GO IDs.

    The published annotations store GO IDs only; this table only supplies the official term names.
    Alternative (merged) IDs get their own row pointing at the primary term's name.
    """
    go_id = models.CharField(max_length=12, primary_key=True)
    name = models.CharField(max_length=300, db_index=True)
    namespace = models.CharField(max_length=30, blank=True, default='')
    primary_id = models.CharField(max_length=12, blank=True, default='', help_text='Set when go_id is an alternative ID')
    obsolete = models.BooleanField(default=False)
    release = models.CharField(max_length=40, blank=True, default='')

    def __str__(self):
        return f'{self.go_id} {self.name}'


class QTLStudy(models.Model):
    """A publication curated in AmaranthQTLdb (studies.csv), stored as published."""
    study_id = models.CharField(max_length=100, primary_key=True)
    year = models.CharField(max_length=10, blank=True, default='')
    authors = models.CharField(max_length=500, blank=True, default='')
    title = models.TextField(blank=True, default='')
    journal = models.CharField(max_length=300, blank=True, default='')
    doi = models.CharField(max_length=200, blank=True, default='')
    pmcid = models.CharField(max_length=30, blank=True, default='')
    species = models.CharField(max_length=300, blank=True, default='')
    design = models.TextField(blank=True, default='')
    reference_genome = models.CharField(max_length=300, blank=True, default='')
    source_database = models.CharField(max_length=100, blank=True, default='AmaranthQTLdb')

    class Meta:
        ordering = ['study_id']

    def __str__(self):
        return self.study_id
