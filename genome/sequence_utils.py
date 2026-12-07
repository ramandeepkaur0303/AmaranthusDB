"""
Sequence extraction utilities using pyfaidx for indexed FASTA access.

Usage in views:
    from genome.sequence_utils import extract_sequence, get_fasta_for_assembly

Functions handle missing/unindexed files gracefully — return empty string on failure.
"""

import os
import logging

from .seqid_aliases import fasta_seqid

logger = logging.getLogger(__name__)

# Cache open Fasta handles to avoid re-opening on every request
_fasta_cache = {}


def _get_fasta(fasta_path):
    """Return a pyfaidx.Fasta handle, cached. Returns None on failure."""
    if not fasta_path or not os.path.isfile(fasta_path):
        return None
    if fasta_path in _fasta_cache:
        return _fasta_cache[fasta_path]
    try:
        from pyfaidx import Fasta
        fa = Fasta(fasta_path)
        _fasta_cache[fasta_path] = fa
        return fa
    except Exception as exc:
        logger.warning('Failed to open FASTA %s: %s', fasta_path, exc)
        return None


def get_fasta_for_assembly(assembly):
    """Get a pyfaidx.Fasta handle for the given GenomeAssembly, or None."""
    return _get_fasta(assembly.local_fasta_path)


def extract_sequence(assembly, chrom_name, start, end, strand='+'):
    """Extract a genomic sequence from an indexed FASTA.

    Parameters
    ----------
    assembly : GenomeAssembly instance
    chrom_name : str — sequence/chromosome name as it appears in the FASTA
    start : int — 1-based start coordinate
    end : int — 1-based end coordinate (inclusive)
    strand : str — '+' or '-'

    Returns
    -------
    str : the nucleotide sequence, or '' if unavailable.
    """
    fa = get_fasta_for_assembly(assembly)
    if fa is None:
        return ''
    try:
        chrom_name = fasta_seqid(assembly, chrom_name, fa)   # annotation name -> FASTA name if they differ
        if not chrom_name:
            return ''
        seq_len = len(fa[chrom_name])
        s = max(0, start - 1)  # pyfaidx uses 0-based
        e = min(end, seq_len)
        seq = str(fa[chrom_name][s:e])
        if strand == '-':
            seq = reverse_complement(seq)
        return seq
    except Exception as exc:
        logger.warning('Sequence extraction failed for %s:%d-%d: %s',
                       chrom_name, start, end, exc)
        return ''


def extract_cds_sequence(assembly, gene):
    """Extract concatenated CDS sequence for a gene's primary transcript."""
    fa = get_fasta_for_assembly(assembly)
    if fa is None:
        return ''
    try:
        tx = gene.transcripts.filter(is_primary=True).first()
        if not tx:
            tx = gene.transcripts.first()
        if not tx:
            return ''
        cds_regions = tx.cds_regions.order_by('start').all()
        if not cds_regions:
            return ''
        chrom_name = fasta_seqid(assembly, gene.chromosome.name if gene.chromosome else '', fa)
        if not chrom_name:
            return ''
        seq_len = len(fa[chrom_name])
        parts = []
        for cds in cds_regions:
            s = max(0, cds.start - 1)
            e = min(cds.end, seq_len)
            parts.append(str(fa[chrom_name][s:e]))
        seq = ''.join(parts)
        if gene.strand == '-':
            seq = reverse_complement(seq)
        return seq
    except Exception as exc:
        logger.warning('CDS extraction failed for %s: %s', gene.gene_id, exc)
        return ''


def translate_cds(cds_seq):
    """Translate a CDS nucleotide sequence to protein (standard genetic code)."""
    codon_table = {
        'TTT': 'F', 'TTC': 'F', 'TTA': 'L', 'TTG': 'L',
        'CTT': 'L', 'CTC': 'L', 'CTA': 'L', 'CTG': 'L',
        'ATT': 'I', 'ATC': 'I', 'ATA': 'I', 'ATG': 'M',
        'GTT': 'V', 'GTC': 'V', 'GTA': 'V', 'GTG': 'V',
        'TCT': 'S', 'TCC': 'S', 'TCA': 'S', 'TCG': 'S',
        'CCT': 'P', 'CCC': 'P', 'CCA': 'P', 'CCG': 'P',
        'ACT': 'T', 'ACC': 'T', 'ACA': 'T', 'ACG': 'T',
        'GCT': 'A', 'GCC': 'A', 'GCA': 'A', 'GCG': 'A',
        'TAT': 'Y', 'TAC': 'Y', 'TAA': '*', 'TAG': '*',
        'CAT': 'H', 'CAC': 'H', 'CAA': 'Q', 'CAG': 'Q',
        'AAT': 'N', 'AAC': 'N', 'AAA': 'K', 'AAG': 'K',
        'GAT': 'D', 'GAC': 'D', 'GAA': 'E', 'GAG': 'E',
        'TGT': 'C', 'TGC': 'C', 'TGA': '*', 'TGG': 'W',
        'CGT': 'R', 'CGC': 'R', 'CGA': 'R', 'CGG': 'R',
        'AGT': 'S', 'AGC': 'S', 'AGA': 'R', 'AGG': 'R',
        'GGT': 'G', 'GGC': 'G', 'GGA': 'G', 'GGG': 'G',
    }
    seq = cds_seq.upper()
    protein = []
    for i in range(0, len(seq) - 2, 3):
        codon = seq[i:i+3]
        aa = codon_table.get(codon, 'X')
        if aa == '*':
            break
        protein.append(aa)
    return ''.join(protein)


def reverse_complement(seq):
    """Return the reverse complement of a DNA sequence."""
    comp = str.maketrans('ACGTacgt', 'TGCAtgca')
    return seq.translate(comp)[::-1]


def assembly_has_fasta(assembly):
    """Check if an assembly has an indexed FASTA available."""
    path = assembly.local_fasta_path
    return bool(path and os.path.isfile(path))
