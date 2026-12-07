from django.contrib import admin
from .models import Species, GenomeAssembly, Chromosome, Gene, FunctionalAnnotation, QTL


@admin.register(Species)
class SpeciesAdmin(admin.ModelAdmin):
    list_display = ('name', 'common_name', 'family', 'order', 'clade', 'chromosome_number')
    search_fields = ('name', 'common_name')


@admin.register(GenomeAssembly)
class GenomeAssemblyAdmin(admin.ModelAdmin):
    list_display = ('assembly_name', 'species', 'assembly_level', 'genome_size_mb', 'num_genes', 'is_reference')
    list_filter = ('species', 'assembly_level', 'is_reference')
    search_fields = ('assembly_name', 'assembly_accession')


@admin.register(Chromosome)
class ChromosomeAdmin(admin.ModelAdmin):
    list_display = ('name', 'assembly', 'length', 'num_genes')
    list_filter = ('assembly__species',)


@admin.register(Gene)
class GeneAdmin(admin.ModelAdmin):
    list_display = ('gene_id', 'symbol', 'assembly', 'chromosome', 'gene_type', 'start', 'end')
    list_filter = ('assembly__species', 'gene_type')
    search_fields = ('gene_id', 'symbol', 'name', 'description')


@admin.register(FunctionalAnnotation)
class FunctionalAnnotationAdmin(admin.ModelAdmin):
    list_display = ('gene', 'source', 'accession')
    list_filter = ('source',)
    search_fields = ('accession', 'description')


@admin.register(QTL)
class QTLAdmin(admin.ModelAdmin):
    list_display = ('name', 'trait', 'trait_category', 'assembly', 'chromosome', 'source_database')
    list_filter = ('trait_category', 'source_database', 'assembly__species')
    search_fields = ('name', 'trait', 'candidate_genes', 'source_record_id')
