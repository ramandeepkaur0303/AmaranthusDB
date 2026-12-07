# AmaranthusDB

AmaranthusDB is a comparative genomics database for the genus *Amaranthus*. It brings together published genome assemblies, gene annotations, RNA-seq expression studies and QTL records for 12 species (43 assemblies, 458,396 annotated genes) and provides tools to search, compare and download them. It is built with Django, JBrowse 2 and NCBI BLAST+.

A page-by-page tour with screenshots is in [`docs/index.html`](docs/index.html) (published with GitHub Pages).

Authors: Ramandeep Kaur, Ankush Sharma, Patrick J. Tranel
Tranel Lab, Department of Crop Sciences, University of Illinois Urbana-Champaign; Plant Genome Mapping Laboratory, University of Georgia
Contact: kaur23@illinois.edu

Presented at NCWSS 2026.

## Data

- Published genome assemblies, annotations, expression tables and QTL records were downloaded from their original sources, checked against the published checksums, and loaded as published. Gene IDs are the published IDs; where both haplotypes of an assembly share the same IDs, `_hap1` or `_hap2` is appended to keep them unique.
- Expression values are the authors' published count tables. They were not reprocessed. Study gene IDs from older annotations are linked to the current assemblies by reciprocal best protein matches (DIAMOND blastp).
- QTL and GWAS records come from AmaranthQTLdb (342 loci from 23 publications). Each record is shown on the reference genome used by its own study.
- The *A. acanthochiton*, *A. arenicola*, *A. floridanus* and *A. spinosus* assemblies are from Raiyemo et al. (2026, bioRxiv preprint) and have not yet been publicly released.
- Results computed by AmaranthusDB are: gene families and orthologs (OrthoFinder 3.2), collinear blocks (DIAMOND blastp and MCScanX), and co-expression correlations. The Help page describes how each was produced.
- The population diversity pages are in development.

## Pages

Each page is shown with a screenshot and a short description in [`docs/index.html`](docs/index.html).

| No. | Page | Path | What it does |
|---|---|---|---|
| 01 | [Home](docs/images/01_home.jpg) | `/` | Database summary, search box and links to all tools |
| 02 | [Species browser](docs/images/02_species_browser.jpg) | `/genome/species/` | All 12 species with chromosome number and assembly count |
| 03 | [Species page](docs/images/03_species_page_palmeri.jpg) | `/genome/species/<id>/` | Species summary and its assemblies grouped by project |
| 04 | [Gene search](docs/images/04_gene_search.jpg) | `/genome/genes/` | Search by gene ID, name, description or functional term |
| 05 | [Gene page](docs/images/05_gene_page.jpg) | `/genome/gene/<gene_id>/` | Region view, annotation, structure, neighbours, expression, sequences |
| 06 | [BLAST](docs/images/06_blast.jpg) | `/genome/blast/` | BLAST+ against genomes or proteins |
| 07 | [JBrowse genome browser](docs/images/07_jbrowse.jpg) | `/genome/jbrowse/` | JBrowse 2 view of any assembly with its gene models |
| 08 | [Sequence fetch](docs/images/08_sequence_fetch.jpg) | `/genome/sequence-fetch/` | Sequences by region or by gene list |
| 09 | [Gene ID converter](docs/images/09_gene_id_converter.jpg) | `/genome/gene-id-converter/` | Convert gene IDs between assemblies through orthologs |
| 10 | [Dot plot](docs/images/10_dotplot.jpg) | `/genome/dotplot/` | Whole-genome dot plot of collinear gene pairs |
| 11 | [Synteny plotter](docs/images/11_synteny_plotter.jpg) | `/genome/synteny/` | Ribbon plot of collinear blocks between two assemblies |
| 12 | [Pangenome](docs/images/12_pangenome.jpg) | `/genome/pangenome/` | Core, soft-core, shell and private gene families |
| 13 | [Pangenome family](docs/images/13_pangenome_family.jpg) | `/genome/pangenome/family/<og_id>/` | Gene tree, copy number and members of one family |
| 14 | [Expression atlas](docs/images/14_expression_atlas.jpg) | `/genome/expression/` | Published RNA-seq studies |
| 15 | [Expression heatmap](docs/images/15_expression_heatmap.jpg) | `/genome/expression/?dataset=<id>` | Heatmap and per-sample profiles within one study |
| 16 | [Co-expression](docs/images/16_coexpression.jpg) | `/genome/coexpression/` | Genes most correlated with a query gene in one study |
| 17 | [Pathway search](docs/images/17_pathway_search.jpg) | `/genome/pathways/` | Genes by KEGG, GO, InterPro or PANTHER term |
| 18 | [QTL browser](docs/images/18_qtl_browser.jpg) | `/genome/qtl/browse/` | Search, filter and export QTL and GWAS records |
| 19 | [QTL record](docs/images/19_qtl_record.jpg) | `/genome/qtl/<id>/` | One locus with its study and source publication |
| 20 | [Linkage maps](docs/images/20_linkage_maps.jpg) | `/genome/qtl/linkage-maps/` | Published linkage maps |
| 21 | [Germplasm](docs/images/21_germplasm.jpg) | `/genome/passport/` | Germplasm passport records |
| 22 | [Population diversity](docs/images/22_population_diversity.jpg) | `/genome/variation/` | Published diversity statistics by region (in development) |
| 23 | [Downloads](docs/images/23_downloads.jpg) | `/genome/downloads/` | Files of each assembly |
| 24 | [Help](docs/images/24_help.jpg) | `/help/` | How to use each page and where its data come from |

Other pages in the URL configuration:

| No. | Page | Path |
|---|---|---|
| 25 | [Assembly page](docs/images/25_assembly_page.jpg) | `/genome/assembly/<id>/` |
| 26 | [Species profile](docs/images/26_species_wiki.jpg) | `/genome/species/<id>/wiki/` |
| 27 | [Statistics](docs/images/27_statistics.jpg) | `/genome/statistics/` |
| 28 | [Population genome browser](docs/images/28_popamaranth_browser.jpg) (in development) | `/genome/variation/popamaranth/` |
| 29 | [Germplasm accession](docs/images/29_germplasm_accession.jpg) | `/genome/germplasm/<id>/` |
| 30 | [About](docs/images/30_about.jpg) | `/about/` |
| 31 | [News](docs/images/31_news.jpg) | `/news/` |
| 32 | [Contact](docs/images/32_contact.jpg) | `/contact/` |
| 33 | [Contribute](docs/images/33_contribute.jpg) | `/contribute/` |

Account pages (login, sign-up, password reset, profile), the download cart, the admin dashboard and the Django admin are not shown. An account is optional; every page and download works without one.

## Example: acetolactate synthase (ALS)

ALS is the target site of ALS-inhibiting herbicides. This example follows the *A. palmeri* ALS gene through the database.

1. Gene search for `acetolactate synthase` returns 72 genes across the annotated assemblies. One of them is AmaPaChr09Ag154910 on chromosome Chr09A of the *A. palmeri* hap1 assembly, annotated as acetolactate synthase 1, chloroplastic-like.
2. The Gene ID converter maps it to the waterhemp (*A. tuberculatus* hap1) gene AmaTu_Chr08Ag170700 as a 1:1 OrthoFinder ortholog, and a blastp search of the ALS protein against *A. tuberculatus* gives the same gene as the top hit.
3. Both genes belong to gene family OG0012639, which has exactly one gene in each of the 17 annotated assemblies (a core family).
4. In the synteny plotter for *A. palmeri* hap1 against *A. tuberculatus* hap1, the two genes lie in a collinear block of 1,079 gene pairs between Chr09A and Chr08A, in the same orientation.
5. In the Expression Atlas, study GSE326567 shows ALS expression in herbicide-resistant and susceptible *A. palmeri* after several herbicide treatments, and the co-expression page lists the genes whose expression follows it most closely in that study.

## Running locally

The repository contains the code only. Genome, annotation, expression and QTL data, the database and BLAST databases are not included.

```bash
pip install -r requirements.txt
cp .env.example .env          # then set DJANGO_SECRET_KEY and the database settings
python manage.py migrate
python manage.py runserver    # http://127.0.0.1:8000
```

SQLite is the default database; set `DB_ENGINE=postgresql` and the `POSTGRES_*` variables in `.env` to use PostgreSQL. BLAST requires NCBI BLAST+ on the `PATH`. The JBrowse 2 web build is not included; place a JBrowse 2 release in `static/jbrowse2/` to use the genome browser.

## License

The code is released under the MIT License (see [LICENSE](LICENSE)). The screenshots in `docs/images/` are copyright the authors. The data shown in the database remain under the terms of their original publications.
