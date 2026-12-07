"""Read-only access to the OrthoFinder results used by the Pangenome Browser's family views.

Files (from the user's OrthoFinder 3.2 run, never modified):
  Resolved_Gene_Trees/Resolved_Gene_Trees.txt   one line per orthogroup: "OGxxxxxxx: <newick>;"
  Gene_Duplication_Events/Duplications.tsv       duplication events, by gene-tree node
  Species_Tree/SpeciesTree_rooted.txt            species tree of the 17 assemblies (OrthoFinder labels)
  ../../orthofinder_assemblies.tsv               OrthoFinder label -> database assembly id
"""
import os
import re
from functools import lru_cache

from django.conf import settings

RUN = os.path.join(settings.BASE_DIR, 'orthology', 'orthofinder', 'run_20261202', 'results', 'Results_Dec02')
MANIFEST = os.path.join(settings.BASE_DIR, 'orthology', 'orthofinder', 'orthofinder_assemblies.tsv')
MIN_DUP_SUPPORT = 0.5          # OrthoFinder's own default for reporting duplications


@lru_cache(maxsize=1)
def _trees():
    out = {}
    path = os.path.join(RUN, 'Resolved_Gene_Trees', 'Resolved_Gene_Trees.txt')
    try:
        with open(path, encoding='utf-8') as fh:
            for line in fh:
                og, _, newick = line.partition(': ')
                if newick:
                    out[og.strip()] = newick.strip()
    except OSError:
        pass
    return out


@lru_cache(maxsize=1)
def _duplications():
    out = {}
    path = os.path.join(RUN, 'Gene_Duplication_Events', 'Duplications.tsv')
    try:
        with open(path, encoding='utf-8') as fh:
            next(fh)
            for line in fh:
                p = line.rstrip('\n').split('\t')
                if len(p) >= 5:
                    try:
                        support = float(p[3])
                    except ValueError:
                        continue
                    if support >= MIN_DUP_SUPPORT:
                        out.setdefault(p[0], []).append({'node': p[2], 'support': support, 'type': p[4], 'at': p[1]})
    except OSError:
        pass
    return out


@lru_cache(maxsize=1)
def _label_to_assembly():
    out = {}
    try:
        with open(MANIFEST, encoding='utf-8') as fh:
            for line in fh:
                p = line.rstrip('\n').split('\t')
                if len(p) >= 2 and p[1].isdigit():
                    out[p[0]] = int(p[1])
    except OSError:
        pass
    return out


@lru_cache(maxsize=1)
def species_tree():
    """Species tree newick with leaves renamed to database assembly ids ("a<id>")."""
    try:
        newick = open(os.path.join(RUN, 'Species_Tree', 'SpeciesTree_rooted.txt'), encoding='utf-8').read().strip()
    except OSError:
        return ''
    labels = _label_to_assembly()
    return re.sub(r'(?<=[(,])([A-Za-z0-9_.]+)(?=:)', lambda m: f"a{labels[m.group(1)]}" if m.group(1) in labels else m.group(1), newick)


def leaf_order(newick):
    return re.findall(r'(?<=[(,])([^():,;]+)(?=:)', newick)


def gene_tree(og_id, member_ids):
    """Gene tree for an orthogroup, as written by OrthoFinder, plus a leaf -> database gene id lookup.

    OrthoFinder replaces ':' in sequence names with '_' (A. cruentus "gene:Amacr..."). The tree text is kept
    as OrthoFinder wrote it (a ':' inside a leaf name would break the Newick format); `leaf_map` gives the
    database gene id for every leaf.
    """
    newick = _trees().get(og_id, '')
    if not newick:
        return None
    by_of_name = {g.replace(':', '_'): g for g in member_ids}
    leaf_map = {leaf: by_of_name.get(leaf, leaf) for leaf in leaf_order(newick)}
    return {'newick': newick, 'leaf_map': leaf_map, 'duplications': _duplications().get(og_id, [])}
