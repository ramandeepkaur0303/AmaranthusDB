"""
load_local_genome — Load genome + annotation from a local directory.

Expects a directory containing:
  - A FASTA file (*.fa, *.fasta, *.fna — plain or .gz)
  - A GFF3 file  (*.gff, *.gff3 — plain or .gz)

The command will:
  1. Index the FASTA with pyfaidx (creates .fai)
  2. Create/update Species + GenomeAssembly records
  3. Parse GFF3 and bulk-load Gene, Transcript, Exon, CDS
  4. Populate Chromosome records with real lengths from the FASTA index
  5. Store the local_fasta_path on the assembly for sequence_fetch

Usage
-----
  python manage.py load_local_genome /path/to/genome_dir \\
      --species-name "Amaranthus palmeri" \\
      --assembly-name "Apalmeri_hap1_v01" \\
      --accession "GCA_051800445.1"

  # Or auto-detect files in the directory:
  python manage.py load_local_genome /path/to/genome_dir \\
      --species-name "Amaranthus palmeri"

  # Dry-run:
  python manage.py load_local_genome /path/to/genome_dir --dry-run
"""

import glob
import gzip
import os
import re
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

FASTA_EXTS = ('.fa', '.fasta', '.fna', '.fa.gz', '.fasta.gz', '.fna.gz')
GFF_EXTS = ('.gff', '.gff3', '.gff.gz', '.gff3.gz')


def _find_file(directory, extensions):
    """Find the first file in directory matching any of the extensions."""
    for f in sorted(os.listdir(directory)):
        for ext in extensions:
            if f.endswith(ext):
                return os.path.join(directory, f)
    return None


def _resolve_input_path(directory, value):
    """Resolve an override path relative to the assembly directory when needed."""
    if not value:
        return ''
    if os.path.isabs(value):
        return value
    return os.path.join(directory, value)


def _parse_attrs(attr_str):
    return dict(_ATTR_RE.findall(attr_str))


def _extract_dbxref(dbxref_str, key):
    for part in dbxref_str.split(','):
        if part.startswith(key + ':'):
            return part.split(':', 1)[1]
    return ''


def _open_file(path):
    """Open a plain or gzip file for reading text lines."""
    if path.endswith('.gz'):
        return gzip.open(path, 'rt', encoding='utf-8')
    return open(path, 'r', encoding='utf-8')


def _decompress_if_needed(fasta_path):
    """If FASTA is gzipped, decompress to a plain file for pyfaidx indexing."""
    if not fasta_path.endswith('.gz'):
        return fasta_path
    plain_path = fasta_path[:-3]  # remove .gz
    if os.path.exists(plain_path):
        return plain_path
    import shutil
    with gzip.open(fasta_path, 'rb') as f_in:
        with open(plain_path, 'wb') as f_out:
            shutil.copyfileobj(f_in, f_out)
    return plain_path


def parse_gff3_full(fileobj, stdout=None):
    """Parse a GFF3 stream into nested dicts."""
    genes = {}
    transcripts = {}
    exon_list = []
    cds_list = []
    parent_map = {}
    line_count = 0

    for line in fileobj:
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


class Command(BaseCommand):
    help = 'Load genome + annotation from a local directory containing FASTA and GFF3 files.'

    def add_arguments(self, parser):
        parser.add_argument('directory', type=str,
                            help='Path to directory containing FASTA and GFF3 files.')
        parser.add_argument('--species-name', type=str, required=True,
                            help='Species name, e.g. "Amaranthus palmeri"')
        parser.add_argument('--common-name', type=str, default='')
        parser.add_argument('--assembly-name', type=str, default='',
                            help='Assembly name (defaults to directory basename)')
        parser.add_argument('--accession', type=str, default='',
                            help='Assembly accession (e.g. GCA_051800445.1)')
        parser.add_argument('--assembly-level', type=str, default='chromosome',
                            choices=['chromosome', 'scaffold', 'contig', 'complete'])
        parser.add_argument('--taxonomy-id', type=str, default='')
        parser.add_argument('--fasta', type=str, default='',
                            help='Override: path to FASTA file')
        parser.add_argument('--gff3', type=str, default='',
                            help='Override: path to GFF3 file')
        parser.add_argument('--batch-size', type=int, default=5000)
        parser.add_argument('--dry-run', action='store_true')
        parser.add_argument('--fasta-only', action='store_true',
                            help='Only index FASTA and register assembly (skip GFF3 loading)')
        parser.add_argument('--id-suffix', type=str, default=None,
                            help='Suffix appended to every gene/transcript ID (e.g. "_hap2"). Use when '
                                 'another assembly already uses the same source IDs. Saved on the '
                                 'assembly; omit on later runs to reuse the saved value.')
        parser.add_argument('--replace', action='store_true',
                            help='Delete this assembly\'s existing genes (with transcripts, exons, CDS and '
                                 'annotations) and chromosome records before loading.')

    def _check_id_collisions(self, assembly, model, id_field, assembly_lookup, new_ids, label):
        """Abort if any incoming ID is already owned by a different assembly.

        Gene and transcript IDs are global primary keys, so a collision would otherwise
        silently drop features or attach them to another assembly's records.
        """
        clashes = []
        id_list = list(new_ids)
        for i in range(0, len(id_list), 900):  # stay under SQLite's variable limit
            clashes.extend(
                model.objects.filter(**{f'{id_field}__in': id_list[i:i + 900]})
                .exclude(**{assembly_lookup: assembly})
                .values_list(id_field, f'{assembly_lookup}__assembly_name')
            )
        if clashes:
            owners = sorted({owner for _, owner in clashes})
            sample = ', '.join(cid for cid, _ in clashes[:5])
            raise CommandError(
                f'{len(clashes)} {label} IDs already belong to other assemblies ({", ".join(owners)}), '
                f'e.g. {sample}. Re-run with --id-suffix (e.g. "_hap2") so this assembly\'s IDs are unique.'
            )

    def handle(self, *args, **options):
        directory = os.path.abspath(options['directory'])
        if not os.path.isdir(directory):
            raise CommandError(f'Not a directory: {directory}')

        species_name = options['species_name'].strip()
        common_name = options['common_name'].strip()
        assembly_name = options['assembly_name'].strip() or os.path.basename(directory)
        accession = options['accession'].strip()
        assembly_level = options['assembly_level']
        taxonomy_id = options['taxonomy_id'].strip()
        batch_size = options['batch_size']
        dry_run = options['dry_run']
        fasta_only = options['fasta_only']

        # -- find files ---------------------------------------------------------
        fasta_path = _resolve_input_path(directory, options['fasta'].strip()) or _find_file(directory, FASTA_EXTS)
        gff3_override = _resolve_input_path(directory, options['gff3'].strip())
        gff3_path = gff3_override or (None if fasta_only else _find_file(directory, GFF_EXTS))

        if not fasta_path:
            raise CommandError(f'No FASTA file found in {directory}')
        if not gff3_path and not fasta_only:
            raise CommandError(f'No GFF3 file found in {directory}. Use --fasta-only to skip.')

        self.stdout.write(f'Directory: {directory}')
        self.stdout.write(f'FASTA:     {fasta_path}')
        if gff3_path:
            self.stdout.write(f'GFF3:      {gff3_path}')

        # -- index FASTA --------------------------------------------------------
        self.stdout.write('Indexing FASTA with pyfaidx ...')
        plain_fasta = _decompress_if_needed(fasta_path)
        try:
            from pyfaidx import Fasta
            fa = Fasta(plain_fasta)
            chr_lengths = {name: len(fa[name]) for name in fa.keys()}
            fa.close()
        except Exception as exc:
            raise CommandError(f'FASTA indexing failed: {exc}')
        self.stdout.write(f'  Indexed {len(chr_lengths)} sequences, '
                         f'total {sum(chr_lengths.values()):,} bp')

        if dry_run:
            self.stdout.write(self.style.WARNING('[dry-run] Would create species/assembly/chromosomes.'))
            if gff3_path and not fasta_only:
                with _open_file(gff3_path) as fh:
                    parse_gff3_full(fh, self.stdout)
            self.stdout.write(self.style.WARNING('Dry run — nothing written.'))
            return

        # -- species + assembly -------------------------------------------------
        species, sp_new = Species.objects.get_or_create(
            name=species_name,
            defaults={
                'common_name': common_name,
                'family': 'Amaranthaceae',
                'order': 'Caryophyllales',
                'clade': 'Eudicots',
                'taxonomy_id': taxonomy_id,
            },
        )
        self.stdout.write(f'  Species: {species.name} ({"new" if sp_new else "existing"})')

        genome_size_mb = round(sum(chr_lengths.values()) / 1e6, 2)

        assembly, asm_new = GenomeAssembly.objects.get_or_create(
            species=species,
            assembly_accession=accession if accession else assembly_name,
            defaults={
                'assembly_name': assembly_name,
                'assembly_level': assembly_level,
                'genome_size_mb': genome_size_mb,
                'num_scaffolds': len(chr_lengths),
                'release_date': date.today(),
                'local_fasta_path': os.path.abspath(plain_fasta),
                'local_gff3_path': os.path.abspath(gff3_path) if gff3_path else '',
            },
        )
        if not asm_new:
            # update local paths even if assembly existed
            assembly.local_fasta_path = os.path.abspath(plain_fasta)
            if gff3_path:
                assembly.local_gff3_path = os.path.abspath(gff3_path)
            assembly.genome_size_mb = genome_size_mb
            assembly.save(update_fields=['local_fasta_path', 'local_gff3_path', 'genome_size_mb'])
        self.stdout.write(f'  Assembly: {assembly.assembly_name} ({"new" if asm_new else "existing"})')

        if options['id_suffix'] is not None and options['id_suffix'] != assembly.feature_id_suffix:
            assembly.feature_id_suffix = options['id_suffix'].strip()
            assembly.save(update_fields=['feature_id_suffix'])
        if assembly.feature_id_suffix:
            self.stdout.write(f'  Feature ID suffix: "{assembly.feature_id_suffix}"')

        # -- parse GFF3 and validate IDs before anything is deleted or written ----
        if not fasta_only:
            self.stdout.write('Parsing GFF3 hierarchy ...')
            with _open_file(gff3_path) as fh:
                genes, transcripts, exons_raw, cds_raw, parent_map = parse_gff3_full(fh, self.stdout)

            for g in genes.values():
                g['source_gene_id'] = g['gene_id']
                g['gene_id'] = assembly.namespaced_feature_id(g['gene_id'])
                if assembly.feature_id_suffix and not g['locus_tag']:
                    g['locus_tag'] = g['source_gene_id']
            for tx in transcripts.values():
                tx['transcript_id'] = assembly.namespaced_feature_id(tx['transcript_id'])
            # Gene/transcript IDs are global primary keys: refuse IDs owned by another assembly.
            self._check_id_collisions(assembly, Gene, 'gene_id', 'assembly',
                                      {g['gene_id'] for g in genes.values()}, 'gene')
            self._check_id_collisions(assembly, Transcript, 'transcript_id', 'gene__assembly',
                                      {tx['transcript_id'] for tx in transcripts.values()}, 'transcript')

        if options['replace']:
            self.stdout.write('Removing existing genes and chromosomes for this assembly ...')
            with transaction.atomic():
                # Delete children explicitly: far faster than the ORM cascade collector on large assemblies.
                tx_ids = Transcript.objects.filter(gene__assembly=assembly).values('transcript_id')
                Exon.objects.filter(transcript_id__in=tx_ids)._raw_delete(Exon.objects.db)
                CDS.objects.filter(transcript_id__in=tx_ids)._raw_delete(CDS.objects.db)
                Gene.objects.filter(assembly=assembly).delete()
                assembly.chromosomes.all().delete()
        elif not fasta_only and Gene.objects.filter(assembly=assembly).exists():
            raise CommandError(
                f'Assembly "{assembly.assembly_name}" already has genes loaded. Re-run with --replace '
                'to reload it (loading on top would duplicate exons and CDS).'
            )

        # -- chromosomes with real lengths from FASTA index ---------------------
        self.stdout.write(f'Creating {len(chr_lengths)} chromosome/scaffold records ...')
        chr_map = {}
        for seqid, length in chr_lengths.items():
            c, _ = Chromosome.objects.update_or_create(
                assembly=assembly, name=seqid,
                defaults={'length': length},
            )
            chr_map[seqid] = c

        if fasta_only:
            assembly.num_chromosomes = sum(1 for l in chr_lengths.values() if l > 1_000_000)
            assembly.save(update_fields=['num_chromosomes'])
            self.stdout.write(self.style.SUCCESS(
                f'FASTA-only done. Assembly "{assembly}" registered with '
                f'{len(chr_lengths)} sequences, {genome_size_mb} Mb.'))
            return

        # -- bulk create genes ---------------------------------------------------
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
            Gene.objects.bulk_create(gene_objs, batch_size=batch_size)

        gene_count = Gene.objects.filter(assembly=assembly).count()
        self.stdout.write(self.style.SUCCESS(f'  {gene_count} genes loaded.'))

        # -- build gene lookup ---------------------------------------------------
        raw_to_gene_id = {raw_id: g['gene_id'] for raw_id, g in genes.items()}

        # -- bulk create transcripts ---------------------------------------------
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
            Transcript.objects.bulk_create(tx_objs, batch_size=batch_size)

        tx_count = Transcript.objects.filter(gene__assembly=assembly).count()
        self.stdout.write(self.style.SUCCESS(f'  {tx_count} transcripts loaded.'))

        # -- build transcript lookup ---------------------------------------------
        raw_to_tx_id = {raw_id: tx['transcript_id'] for raw_id, tx in transcripts.items()}

        # -- bulk create exons ---------------------------------------------------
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

        # -- bulk create CDS -----------------------------------------------------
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

        # -- update assembly stats -----------------------------------------------
        protein_count = Transcript.objects.filter(
            gene__assembly=assembly, cds_regions__isnull=False,
        ).distinct().count()
        assembly.num_genes = gene_count
        assembly.num_proteins = protein_count
        assembly.num_chromosomes = sum(1 for l in chr_lengths.values() if l > 1_000_000)
        assembly.save(update_fields=['num_genes', 'num_proteins', 'num_chromosomes'])

        for c in assembly.chromosomes.all():
            c.num_genes = c.genes_on_chr.count()
            c.save(update_fields=['num_genes'])

        self.stdout.write(self.style.SUCCESS(
            f'\nDone! Assembly "{assembly}" loaded:\n'
            f'  Genome size: {genome_size_mb} Mb\n'
            f'  Sequences:   {len(chr_lengths)}\n'
            f'  Genes:       {gene_count}\n'
            f'  Transcripts: {tx_count}\n'
            f'  Exons:       {exon_count}\n'
            f'  CDS:         {cds_count}\n'
            f'  Proteins:    {protein_count}\n'
            f'  FASTA path:  {plain_fasta}'
        ))
