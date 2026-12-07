"""Sequence-name aliases for assemblies whose genome FASTA and annotation use different names.

Some assemblies are registered with a genome FASTA from one source and an annotation from another,
and the two name the same sequences differently. Example: A. cruentus ASM1942575v1 has an NCBI FASTA
(``CM033450.1``) and an ORCAE annotation (``chr01``). The data files are kept exactly as published;
this module only translates names when a sequence is looked up.

An assembly has aliases when ``data/annotations/seqid_aliases/<assembly_accession>.tsv`` exists:
tab-separated, ``#`` comment lines, column 1 = name in the FASTA, column 2 = name in the annotation.
The same file is served to JBrowse as its RefNameAliasAdapter input (column 1 = canonical FASTA name).
"""
import os
from functools import lru_cache
from pathlib import Path

ALIAS_DIR = Path(__file__).resolve().parents[1] / 'data' / 'annotations' / 'seqid_aliases'


def alias_file_path(assembly):
    """Path to the assembly's alias table, or '' when it has none."""
    accession = (assembly.assembly_accession or '').strip()
    if not accession:
        return ''
    path = ALIAS_DIR / f'{accession}.tsv'
    return str(path) if path.is_file() else ''


@lru_cache(maxsize=None)
def _load(path, mtime):
    annotation_to_fasta = {}
    with open(path, encoding='utf-8') as handle:
        for line in handle:
            if line.startswith('#') or not line.strip():
                continue
            fields = line.rstrip('\r\n').split('\t')
            if len(fields) >= 2 and fields[0] and fields[1]:
                annotation_to_fasta[fields[1]] = fields[0]
    return annotation_to_fasta


def fasta_seqid(assembly, name, fasta):
    """Return the name under which ``name`` is found in ``fasta``, or '' if it is not there.

    ``name`` is returned unchanged when the FASTA already contains it, so assemblies without
    an alias table behave exactly as before.
    """
    if not name:
        return ''
    if name in fasta:
        return name
    path = alias_file_path(assembly)
    if not path:
        return ''
    alias = _load(path, os.path.getmtime(path)).get(name, '')
    return alias if alias and alias in fasta else ''
