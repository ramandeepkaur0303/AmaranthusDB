"""
load_genome — Download NCBI annotation and populate the full gene hierarchy.

Parses the GFF3 gene → mRNA/transcript → exon → CDS structure and bulk-loads
Gene, Transcript, Exon, and CDS rows.

Usage
-----
# Download from NCBI by accession (auto-creates Species + Assembly):
  python manage.py load_genome --accession GCF_026212465.1 \
      --species-name "Amaranthus tricolor" --common-name "Tricolor amaranth"

# Load from a local GFF3 for an existing assembly:
  python manage.py load_genome --assembly-id 1 --gff3 /path/to/genomic.gff

# Dry-run (parse only):
  python manage.py load_genome --accession GCF_026212465.1 --dry-run
"""

import gzip
import io
import re
import tempfile
import urllib.request
import zipfile
from collections import defaultdict
from datetime import date
from urllib.parse import unquote

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from genome.models import (
    CDS, Chromosome, Exon, Gene, GenomeAssembly, Species, Transcript,
)

_ATTR_RE = re.compile(r'([^=;]+)=([^;]*)')

GENE_TYPES = {'gene', 'pseudogene'}
TRANSCRIPT_TYPES = {'mRNA', 'transcript', 'tRNA', 'rRNA', 'ncRNA', 'lnc_RNA',
                     'snRNA', 'snoRNA', 'miRNA', 'primary_transcript',
                     'mRNA_TE_gene', 'V_gene_segment', 'C_gene_segment'}
EXON_TYPES = {'exon'}
CDS_TYPES = {'CDS'}


# ---------------------------------------------------------------------------
# GFF3 multi-level parser
# ---------------------------------------------------------------------------

def _parse_attrs(attr_str):
    return dict(_ATTR_RE.findall(attr_str))


def _extract_dbxref(dbxref_str, key):
    """Pull a value from a Dbxref attribute like 'GeneID:123,Genbank:XM_1'."""
    for part in dbxref_str.split(','):
        if part.startswith(key + ':'):
            return part.split(':', 1)[1]
    return ''


def parse_gff3_full(fileobj, stdout=None):
    """Parse a GFF3 stream into nested dicts: genes → transcripts → exons/CDS.

    Returns (genes_list, transcripts_list, exons_list, cds_list) where each
    item is a dict with parsed attributes ready for Django model creation.
    """
    genes = {}            # ID -> gene dict
    transcripts = {}      # ID -> transcript dict
    exon_list = []
    cds_list = []
    parent_map = {}       # child ID -> parent ID (for linking)
    line_count = 0

    for raw in fileobj:
        line = raw.decode('utf-8') if isinstance(raw, bytes) else raw
        line = line.rstrip('\n\r')
        if not line or line.startswith('#'):
            continue
        parts = line.split('\t')
        if len(parts) != 9:
            continue
        line_count += 1

        seqid, source, ftype, start, end, _score, strand, phase, attr_str = parts
        attrs = _parse_attrs(attr_str)
        feat_id = attrs.get('ID', '')
        parent = attrs.get('Parent', '')
        start_i = int(start)
        end_i = int(end)
        strand_c = strand if strand in ('+', '-') else '+'

        if ftype in GENE_TYPES:
            dbxref = attrs.get('Dbxref', '')
            raw_id = feat_id
            gene_id = raw_id[5:] if raw_id.startswith('gene-') else raw_id
            genes[raw_id] = {
                'gene_id': gene_id,
                'seqid': seqid,
                'source': source,
                'start': start_i,
                'end': end_i,
                'strand': strand_c,
                'symbol': attrs.get('Name', ''),
                'name': unquote(attrs.get('description', attrs.get('product', ''))),
                'gene_type': attrs.get('gene_biotype', attrs.get('biotype', 'protein_coding')),
                'description': unquote(attrs.get('description', '')),
                'locus_tag': attrs.get('locus_tag', ''),
                'ncbi_gene_id': _extract_dbxref(dbxref, 'GeneID'),
            }

        elif ftype in TRANSCRIPT_TYPES:
            raw_id = feat_id
            tx_id = raw_id[4:] if raw_id.startswith('rna-') else raw_id
            dbxref = attrs.get('Dbxref', '')
            transcripts[raw_id] = {
                'transcript_id': tx_id,
                'parent_gene_raw': parent,
                'name': unquote(attrs.get('product', attrs.get('Name', ''))),
                'transcript_type': ftype if ftype != 'transcript' else 'mRNA',
                'start': start_i,
                'end': end_i,
                'strand': strand_c,
                'refseq_mrna': _extract_dbxref(dbxref, 'Genbank'),
            }
            if parent:
                parent_map[raw_id] = parent

        elif ftype in EXON_TYPES:
            exon_list.append({
                'parent_raw': parent,
                'start': start_i,
                'end': end_i,
                'phase': int(phase) if phase.isdigit() else 0,
            })

        elif ftype in CDS_TYPES:
            dbxref = attrs.get('Dbxref', '')
            cds_list.append({
                'parent_raw': parent,
                'start': start_i,
                'end': end_i,
                'phase': int(phase) if phase.isdigit() else 0,
                'protein_accession': _extract_dbxref(dbxref, 'Genbank') or attrs.get('protein_id', ''),
            })

    if stdout:
        stdout.write(f'  Parsed {line_count} GFF3 lines.')
        stdout.write(f'  Genes: {len(genes)}, Transcripts: {len(transcripts)}, '
                     f'Exons: {len(exon_list)}, CDS: {len(cds_list)}')

    return genes, transcripts, exon_list, cds_list, parent_map


# ---------------------------------------------------------------------------
# Command
# ---------------------------------------------------------------------------

class Command(BaseCommand):
    help = 'Download NCBI GFF3 and load genes/transcripts/exons/CDS into the database.'

    def add_arguments(self, parser):
        parser.add_argument('--accession', type=str, default='',
                            help='NCBI assembly accession (e.g. GCF_026212465.1).')
        parser.add_argument('--assembly-id', type=int, default=None,
                            help='Existing GenomeAssembly PK to attach data to.')
        parser.add_argument('--gff3', type=str, default='',
                            help='Path to a local GFF3 file (plain or .gz).')
        parser.add_argument('--species-name', type=str, default='')
        parser.add_argument('--common-name', type=str, default='')
        parser.add_argument('--taxonomy-id', type=str, default='')
        parser.add_argument('--batch-size', type=int, default=5000)
        parser.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **options):
        accession = options['accession'].strip()
        gff3_path = options['gff3'].strip()
        assembly_id = options['assembly_id']
        species_name = options['species_name'].strip()
        common_name = options['common_name'].strip()
        taxonomy_id = options['taxonomy_id'].strip()
        batch_size = options['batch_size']
        dry_run = options['dry_run']

        if not accession and not gff3_path:
            raise CommandError('Provide --accession or --gff3.')

        # -- resolve assembly ------------------------------------------------
        assembly = None
        if assembly_id:
            try:
                assembly = GenomeAssembly.objects.get(pk=assembly_id)
            except GenomeAssembly.DoesNotExist:
                raise CommandError(f'Assembly id={assembly_id} not found.')
            self.stdout.write(f'Using assembly: {assembly}')
        elif accession:
            assembly = self._ensure_assembly(
                accession, species_name, common_name, taxonomy_id, dry_run)

        # -- open GFF3 -------------------------------------------------------
        if gff3_path:
            fileobj = self._open_local(gff3_path)
        else:
            fileobj = self._download_gff3(accession)

        # -- parse full hierarchy --------------------------------------------
        self.stdout.write('Parsing GFF3 hierarchy ...')
        genes, transcripts, exons_raw, cds_raw, parent_map = \
            parse_gff3_full(fileobj, self.stdout)
        fileobj.close()

        if dry_run:
            self.stdout.write(self.style.WARNING('Dry run — nothing written.'))
            return
        if assembly is None:
            raise CommandError('No assembly. Provide --assembly-id or --accession.')

        # -- chromosomes -----------------------------------------------------
        chr_map = self._ensure_chromosomes(assembly, genes)

        # -- bulk create genes -----------------------------------------------
        self.stdout.write(f'Inserting {len(genes)} genes ...')
        gene_objs = []
        seen_gene_ids = set()
        for raw_id, g in genes.items():
            gid = g['gene_id']
            if gid in seen_gene_ids:
                continue
            seen_gene_ids.add(gid)
            gene_objs.append(Gene(
                gene_id=gid,
                assembly=assembly,
                chromosome=chr_map.get(g['seqid']),
                symbol=g['symbol'][:100],
                name=g['name'][:500],
                gene_type=g['gene_type'][:100],
                start=g['start'],
                end=g['end'],
                strand=g['strand'],
                description=g['description'][:5000] if g['description'] else '',
                locus_tag=g['locus_tag'][:100],
                ncbi_gene_id=g['ncbi_gene_id'][:50],
                source=g['source'][:100],
            ))

        with transaction.atomic():
            Gene.objects.bulk_create(gene_objs, batch_size=batch_size, ignore_conflicts=True)

        gene_count = Gene.objects.filter(assembly=assembly).count()
        self.stdout.write(self.style.SUCCESS(f'  {gene_count} genes loaded.'))

        # -- build gene lookup for transcript linking -------------------------
        # Map raw GFF3 gene IDs -> actual Gene PKs
        raw_to_gene_id = {raw_id: g['gene_id'] for raw_id, g in genes.items()}

        # -- bulk create transcripts -----------------------------------------
        self.stdout.write(f'Inserting {len(transcripts)} transcripts ...')
        tx_objs = []
        seen_tx_ids = set()
        tx_counter_per_gene = defaultdict(int)
        for raw_id, tx in transcripts.items():
            txid = tx['transcript_id']
            if txid in seen_tx_ids:
                continue
            seen_tx_ids.add(txid)
            parent_gene_raw = tx['parent_gene_raw']
            gene_pk = raw_to_gene_id.get(parent_gene_raw)
            if not gene_pk or gene_pk not in seen_gene_ids:
                continue
            tx_counter_per_gene[gene_pk] += 1
            tx_objs.append(Transcript(
                transcript_id=txid,
                gene_id=gene_pk,
                name=tx['name'][:500],
                transcript_type=tx['transcript_type'][:100],
                start=tx['start'],
                end=tx['end'],
                strand=tx['strand'],
                refseq_mrna=tx['refseq_mrna'][:100],
                is_primary=(tx_counter_per_gene[gene_pk] == 1),
            ))

        with transaction.atomic():
            Transcript.objects.bulk_create(tx_objs, batch_size=batch_size, ignore_conflicts=True)

        tx_count = Transcript.objects.filter(gene__assembly=assembly).count()
        self.stdout.write(self.style.SUCCESS(f'  {tx_count} transcripts loaded.'))

        # -- build transcript lookup for exon/CDS linking ---------------------
        raw_to_tx_id = {raw_id: tx['transcript_id'] for raw_id, tx in transcripts.items()}

        # -- bulk create exons -----------------------------------------------
        self.stdout.write(f'Inserting {len(exons_raw)} exons ...')
        exon_objs = []
        exon_counter = defaultdict(int)
        for ex in exons_raw:
            parent_raw = ex['parent_raw']
            tx_pk = raw_to_tx_id.get(parent_raw)
            if not tx_pk or tx_pk not in seen_tx_ids:
                continue
            exon_counter[tx_pk] += 1
            exon_objs.append(Exon(
                transcript_id=tx_pk,
                start=ex['start'],
                end=ex['end'],
                exon_number=exon_counter[tx_pk],
                phase=ex['phase'],
            ))

        with transaction.atomic():
            Exon.objects.bulk_create(exon_objs, batch_size=batch_size)

        exon_count = Exon.objects.filter(transcript__gene__assembly=assembly).count()
        self.stdout.write(self.style.SUCCESS(f'  {exon_count} exons loaded.'))

        # -- bulk create CDS -------------------------------------------------
        self.stdout.write(f'Inserting {len(cds_raw)} CDS regions ...')
        cds_objs = []
        for cd in cds_raw:
            parent_raw = cd['parent_raw']
            tx_pk = raw_to_tx_id.get(parent_raw)
            if not tx_pk or tx_pk not in seen_tx_ids:
                continue
            cds_objs.append(CDS(
                transcript_id=tx_pk,
                start=cd['start'],
                end=cd['end'],
                phase=cd['phase'],
                protein_accession=cd['protein_accession'][:100],
            ))

        with transaction.atomic():
            CDS.objects.bulk_create(cds_objs, batch_size=batch_size)

        cds_count = CDS.objects.filter(transcript__gene__assembly=assembly).count()
        self.stdout.write(self.style.SUCCESS(f'  {cds_count} CDS regions loaded.'))

        # -- update assembly stats -------------------------------------------
        assembly.num_genes = gene_count
        assembly.num_proteins = cds_count
        assembly.save(update_fields=['num_genes', 'num_proteins'])

        for c in assembly.chromosomes.all():
            c.num_genes = c.genes_on_chr.count()
            c.save(update_fields=['num_genes'])

        self.stdout.write(self.style.SUCCESS(
            f'\nDone! Assembly "{assembly}" loaded:\n'
            f'  Genes: {gene_count}\n'
            f'  Transcripts: {tx_count}\n'
            f'  Exons: {exon_count}\n'
            f'  CDS: {cds_count}'
        ))

    # -----------------------------------------------------------------------
    # helpers
    # -----------------------------------------------------------------------

    def _open_local(self, path):
        if path.endswith('.gz'):
            return gzip.open(path, 'rb')
        return open(path, 'rb')

    def _download_gff3(self, accession):
        url = (f"https://api.ncbi.nlm.nih.gov/datasets/v2/genome/accession/"
               f"{accession}/download?include_annotation_type=GENOME_GFF")
        self.stdout.write(f'Downloading from NCBI: {accession} ...')
        tmp = tempfile.NamedTemporaryFile(suffix='.zip', delete=False)
        try:
            urllib.request.urlretrieve(url, tmp.name)
        except Exception as exc:
            raise CommandError(f'Download failed: {exc}')
        tmp.close()

        zf = zipfile.ZipFile(tmp.name)
        gff_names = [n for n in zf.namelist() if n.endswith('.gff') or n.endswith('.gff3')]
        if not gff_names:
            raise CommandError(f'No GFF file in downloaded zip for {accession}.')
        self.stdout.write(f'  Extracting {gff_names[0]} ...')
        return io.TextIOWrapper(zf.open(gff_names[0]), encoding='utf-8')

    def _ensure_assembly(self, accession, species_name, common_name, taxonomy_id, dry_run):
        if not species_name:
            species_name = f'Unknown ({accession})'
        if dry_run:
            self.stdout.write(f'[dry-run] species="{species_name}", accession={accession}')
            return None

        species, sc = Species.objects.get_or_create(
            name=species_name,
            defaults={
                'common_name': common_name,
                'family': 'Amaranthaceae',
                'order': 'Caryophyllales',
                'clade': 'Eudicots',
                'taxonomy_id': taxonomy_id,
            },
        )
        self.stdout.write(f'  Species: {species.name} ({"new" if sc else "existing"})')

        assembly, ac = GenomeAssembly.objects.get_or_create(
            species=species,
            assembly_accession=accession,
            defaults={
                'assembly_name': accession,
                'assembly_level': 'chromosome',
                'annotation_source': 'NCBI Eukaryotic Annotation Pipeline',
                'release_date': date.today(),
                'is_reference': True,
            },
        )
        self.stdout.write(f'  Assembly: {assembly.assembly_name} ({"new" if ac else "existing"})')
        return assembly

    def _ensure_chromosomes(self, assembly, genes):
        """Create Chromosome stubs for all seqids found in genes."""
        seqids = {g['seqid'] for g in genes.values()}
        existing = {c.name: c for c in assembly.chromosomes.all()}
        chr_map = {}
        for seqid in seqids:
            if seqid in existing:
                chr_map[seqid] = existing[seqid]
            else:
                c, _ = Chromosome.objects.get_or_create(
                    assembly=assembly, name=seqid,
                    defaults={'length': 0})
                chr_map[seqid] = c
        self.stdout.write(f'  Chromosomes/scaffolds: {len(chr_map)}')
        return chr_map
