"""Read-only access to the deposited expression studies for the expression pages.

The submitted GEO files in data/expression_imports/ are only read; nothing is written back.
For display, replicate samples are grouped into conditions using the GEO sample characteristics,
and a condition's value is the arithmetic mean of its submitted values (shown as such on the page).
"""
import csv
import gzip
import re
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path

import numpy as np
from django.conf import settings

IMPORT_ROOT = Path(settings.BASE_DIR) / 'data' / 'expression_imports'
# Sample characteristics that describe replicates or processing, not the experimental condition.
NON_CONDITION_KEYS = {'batch', 'replicate', 'rep', 'individual', 'library', 'cross', 'plant'}


def _norm(text):
    return re.sub(r'[^a-z0-9]', '', (text or '').lower())


@lru_cache(maxsize=16)
def _read_matrix(path_str, _mtime):
    path = Path(path_str)
    with gzip.open(path, 'rt', encoding='utf-8-sig', newline='') as handle:
        first = handle.readline()
        delimiter = ',' if first.count(',') > first.count('\t') else '\t'
        header = next(csv.reader([first], delimiter=delimiter))
        columns = [c.strip().strip('"') for c in header[1:]]
        ids, rows = [], []
        for row in csv.reader(handle, delimiter=delimiter):
            if not row or len(row) != len(columns) + 1:
                continue
            try:
                values = [float(v) for v in row[1:]]
            except ValueError:
                continue
            ids.append(row[0].strip().strip('"'))
            rows.append(values)
    return ids, columns, np.asarray(rows, dtype=float)


def read_matrix(study):
    path = IMPORT_ROOT / study['matrix']
    return _read_matrix(str(path), path.stat().st_mtime)


@lru_cache(maxsize=16)
def _read_soft(path_str, _mtime):
    series, samples, current = OrderedDict(), [], None
    with gzip.open(path_str, 'rt', encoding='utf-8-sig', errors='replace') as handle:
        for raw in handle:
            line = raw.rstrip('\n')
            if line.startswith('^SAMPLE = '):
                current = {'gsm': line.split(' = ', 1)[1].strip(), 'title': '', 'organism': '',
                           'characteristics': OrderedDict(), 'descriptions': [], 'processing': []}
                samples.append(current)
            elif line.startswith('!Series_') and ' = ' in line and current is None:
                key, value = line[1:].split(' = ', 1)
                series.setdefault(key.replace('Series_', ''), []).append(value)
            elif current is not None and ' = ' in line:
                key, value = line.split(' = ', 1)
                if key == '!Sample_title':
                    current['title'] = value.strip()
                elif key == '!Sample_organism_ch1':
                    current['organism'] = value.strip()
                elif key == '!Sample_characteristics_ch1':
                    if ':' in value:
                        k, v = value.split(':', 1)
                        current['characteristics'][k.strip()] = v.strip()
                    else:
                        current['characteristics'][value.strip()] = ''
                elif key == '!Sample_description':
                    current['descriptions'].append(value.strip().strip('"'))
                elif key == '!Sample_data_processing':
                    current['processing'].append(value.strip())
    return series, samples


def read_soft(study):
    path = IMPORT_ROOT / study['soft']
    return _read_soft(str(path), path.stat().st_mtime)


def match_columns(study):
    """Match each matrix column to its GEO sample. Returns (list of sample-or-None, unmatched names)."""
    _, columns, _ = read_matrix(study)
    _, samples = read_soft(study)
    if study.get('organism'):
        samples = [s for s in samples if s['organism'] == study['organism']]
    exact, normal = {}, {}
    for s in samples:
        keys = [s['title']] + s['descriptions'] + [d.split(':', 1)[1].strip() for d in s['descriptions'] if ':' in d]
        for k in keys:
            if k:
                exact.setdefault(k, s)
                normal.setdefault(_norm(k), s)
    strip = re.compile(study['column_strip']) if study.get('column_strip') else None
    matched, unmatched = [], []
    for col in columns:
        name = strip.sub('', col) if strip else col
        s = exact.get(col) or exact.get(name) or normal.get(_norm(col)) or normal.get(_norm(name))
        matched.append(s)
        if s is None:
            unmatched.append(col)
    return matched, unmatched


@lru_cache(maxsize=16)
def _design(key):
    from .views import _expression_studies
    study = _expression_studies()[key]
    _, columns, _ = read_matrix(study)
    matched, unmatched = match_columns(study)
    chars = [m['characteristics'] if m else {} for m in matched]
    all_keys = []
    for c in chars:
        for k in c:
            if k not in all_keys:
                all_keys.append(k)
    factors = [k for k in all_keys
               if k.lower() not in NON_CONDITION_KEYS
               and len({c.get(k, '') for c in chars}) > 1]
    # Factor values in order of first appearance, with control/untreated/time-zero values first.
    control = re.compile(r'(?i)^(control|ck|mock|untreated|wild ?type|0 ?h|0)$')
    factor_values = OrderedDict()
    for k in factors:
        seen = list(OrderedDict.fromkeys(c.get(k, '') for c in chars if c.get(k)))
        factor_values[k] = sorted(seen, key=lambda v: (not control.match(v), seen.index(v)))
    groups = OrderedDict()
    sort_key = {}
    for idx, (col, c) in enumerate(zip(columns, chars)):
        if factors and any(c.values()):
            label = ' · '.join(c.get(k, '') for k in factors)
            sort_key[label] = tuple(factor_values[k].index(c[k]) if c.get(k) in factor_values[k] else 99
                                    for k in factors)
        else:
            label = col
            sort_key[label] = (idx,)
        groups.setdefault(label, []).append(idx)
    ordered = sorted(groups.items(), key=lambda item: sort_key[item[0]])

    # Short labels: the smallest leading set of factors that still tells all conditions apart
    # (e.g. GSE331525 "ovule cells" instead of "seed developmental tissue · ovule cells · 75 days after sowing").
    label_factors = factors
    if len(factors) > 1:
        n_groups = len(groups)
        for size in range(1, len(factors)):
            from itertools import combinations
            hit = next((combo for combo in combinations(factors, size)
                        if len({tuple(c.get(k, '') for k in combo) for c in chars}) == n_groups), None)
            if hit:
                label_factors = list(hit)
                break
    short = {}
    for idx, c in enumerate(chars):
        if factors and any(c.values()):
            full = ' · '.join(c.get(k, '') for k in factors)
            short[full] = ' · '.join(c.get(k, '') for k in label_factors)
    return {
        'columns': columns, 'samples': matched, 'unmatched': unmatched, 'factors': factors,
        'factor_values': factor_values, 'label_factors': label_factors,
        'groups': [{'label': short.get(label, label), 'full': label, 'columns': idxs} for label, idxs in ordered],
    }


def design(key):
    return _design(key)


@lru_cache(maxsize=16)
def _group_means(key):
    from .views import _expression_studies
    study = _expression_studies()[key]
    _, _, values = read_matrix(study)
    groups = _design(key)['groups']
    return np.column_stack([values[:, g['columns']].mean(axis=1) for g in groups])


def group_means(key):
    return _group_means(key)


def display_scale(study, values):
    """Values used only for colour and ranking: log10(x+1) for linear data, submitted values for log data."""
    if study.get('value_scale') == 'log':
        return values
    return np.log10(np.clip(values, 0, None) + 1)


@lru_cache(maxsize=16)
def _gene_links(key):
    """Map submitted IDs to AmaranthusDB genes for studies quantified on a loaded annotation."""
    from .views import _expression_studies
    from .models import Gene, Transcript
    study = _expression_studies()[key]
    asm = study.get('assembly_id')
    if not asm:
        return {}
    ids, _, _ = read_matrix(study)
    wanted = set(ids)
    links = {}
    if study.get('id_mapping'):
        # Study IDs from another annotation, linked through the ExpressionIdMapping table.
        from .models import ExpressionIdMapping
        for m in (ExpressionIdMapping.objects.filter(study=study['accession'], study_gene_id__in=wanted)
                  .values('study_gene_id', 'tier', 'percent_identity', 'gene__gene_id', 'gene__symbol',
                          'gene__description', 'gene__orthogroup_id')):
            links[m['study_gene_id']] = {
                'gene_id': m['gene__gene_id'], 'symbol': m['gene__symbol'],
                'description': m['gene__description'], 'orthogroup_id': m['gene__orthogroup_id'],
                'tier': m['tier'], 'identity': m['percent_identity']}
        return links
    by_tx = dict(Transcript.objects.filter(gene__assembly_id=asm, transcript_id__in=wanted)
                 .values_list('transcript_id', 'gene_id'))
    by_gene = set(Gene.objects.filter(assembly_id=asm, gene_id__in=wanted).values_list('gene_id', flat=True))
    gene_ids = set(by_tx.values()) | by_gene
    info = {g['gene_id']: g for g in Gene.objects.filter(gene_id__in=gene_ids)
            .values('gene_id', 'symbol', 'description', 'orthogroup_id')}
    for sid in ids:
        gid = by_tx.get(sid) or (sid if sid in by_gene else None)
        if gid and gid in info:
            links[sid] = info[gid]
    return links


def gene_links(key):
    return _gene_links(key)


@lru_cache(maxsize=16)
def _gene_index(key):
    """AmaranthusDB gene_id -> list of row indices in the study's matrix (linked studies only)."""
    ids, _, _ = read_matrix(_study(key))
    pos = {sid: i for i, sid in enumerate(ids)}
    index = {}
    for sid, info in _gene_links(key).items():
        index.setdefault(info['gene_id'], []).append(pos[sid])
    return index


def _study(key):
    from .views import _expression_studies
    return _expression_studies()[key]


def gene_expression_summary(gene, max_orthologs=6):
    """Expression of a gene (if linked) and of its OrthoFinder orthologs across the linked studies."""
    from .models import GeneOrtholog
    from .views import _blues, _expression_studies
    studies = _expression_studies()
    linked = [k for k, s in studies.items() if s.get('assembly_id')]
    if not linked:
        return []
    partners = {}
    for a, b, rel in GeneOrtholog.objects.filter(gene_a=gene).values_list('gene_a', 'gene_b', 'relation'):
        partners[b] = rel
    for a, b, rel in GeneOrtholog.objects.filter(gene_b=gene).values_list('gene_a', 'gene_b', 'relation'):
        partners[a] = rel
    out = []
    for key in linked:
        study = studies[key]
        index = _gene_index(key)
        ids, _, _ = read_matrix(study)
        means = _group_means(key)
        disp = display_scale(study, means)
        groups = _design(key)['groups']
        links = _gene_links(key)
        hits = [(gene.gene_id, 'this gene')] if gene.gene_id in index else []
        labels = {'ortholog_one2one': '1:1 ortholog', 'ortholog_one2many': '1:many ortholog',
                  'ortholog_many2many': 'many:many ortholog'}
        hits += [(g, labels.get(rel, rel)) for g, rel in partners.items() if g in index][:max_orthologs]
        rows = []
        for gid, rel in hits:
            for i in index[gid]:
                rel_i = rel
                if rel == 'this gene' and links.get(ids[i], {}).get('tier') == 'partial':
                    rel_i = 'this gene (partial match)'
                lo, hi = float(disp[i].min()), float(disp[i].max())
                cells = []
                for j, g in enumerate(groups):
                    bg, _ = _blues((disp[i, j] - lo) / (hi - lo) if hi > lo else 0.0)
                    cells.append({'bg': bg, 'label': g['label'], 'value': round(float(means[i, j]), 2)})
                rows.append({'gene_id': gid, 'study_id': ids[i], 'relation': rel_i, 'cells': cells})
        if rows:
            out.append({'key': key, 'study': study, 'groups': groups, 'rows': rows})
    return out


# ---------------------------------------------------------------------------
# Co-expression (computed by AmaranthusDB from the published study values)
# ---------------------------------------------------------------------------
COEXPR_MIN_SAMPLES = 20      # correlations over fewer samples are mostly noise
COEXPR_MIN_EXPRESSED = 3     # a gene must have value >= 1 in at least this many samples


def coexpression_studies():
    """Studies with enough samples for co-expression, as {key: study}."""
    from .views import _expression_studies
    out = {}
    for key, s in _expression_studies().items():
        try:
            if len(read_matrix(s)[1]) >= COEXPR_MIN_SAMPLES:
                out[key] = s
        except OSError:
            continue
    return out


def _is_raw_counts(study):
    return 'raw' in (study.get('value_type') or '').lower()


@lru_cache(maxsize=4)
def _coexpr_matrix(key):
    """log2 expression (CPM first for raw counts) of expressed genes, row-standardised for fast Pearson."""
    study = _study(key)
    ids, columns, values = read_matrix(study)
    vals = np.asarray(values, dtype=float)
    if study.get('value_scale') != 'log':
        vals = np.clip(vals, 0, None)
        if _is_raw_counts(study):
            lib = vals.sum(axis=0)
            vals = vals / np.where(lib > 0, lib, 1) * 1e6
        expressed = (vals >= 1).sum(axis=1) >= COEXPR_MIN_EXPRESSED
        vals = np.log2(vals + 1)
    else:
        expressed = np.ones(len(ids), dtype=bool)
    sd = vals.std(axis=1)
    keep = np.where(expressed & (sd > 0))[0]
    sub = vals[keep]
    z = (sub - sub.mean(axis=1, keepdims=True)) / sub.std(axis=1, keepdims=True)
    return keep, z, vals


def _betacf(a, b, x):
    """Continued fraction for the regularised incomplete beta function (Numerical Recipes)."""
    import math
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d; d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
        c = 1.0 + aa / c if abs(c) > 1e-300 else 1e-300
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d; d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
        c = 1.0 + aa / c if abs(c) > 1e-300 else 1e-300
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 3e-12:
            break
    return h


def pearson_pvalue(r, n):
    """Exact two-sided p-value of a Pearson r over n samples (t-test with n-2 df)."""
    import math
    if abs(r) >= 1.0:
        return 0.0
    df = n - 2
    t2 = r * r * df / (1.0 - r * r)
    x = df / (df + t2)
    a, b = df / 2.0, 0.5
    lbeta = math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)
    front = math.exp(math.log(x) * a + math.log(1.0 - x) * b - lbeta)
    if x < (a + 1.0) / (a + b + 2.0):
        return min(1.0, front * _betacf(a, b, x) / a)
    return min(1.0, 1.0 - front * _betacf(b, a, 1.0 - x) / b)


def coexpressed(key, row, top=25):
    """Top genes positively co-expressed with matrix row `row`. Returns None if the gene is not expressed enough."""
    keep, z, vals = _coexpr_matrix(key)
    pos = np.searchsorted(keep, row)
    if pos >= len(keep) or keep[pos] != row:
        return None
    n = z.shape[1]
    r = z @ z[pos] / n
    r[pos] = -np.inf
    order = np.argsort(-r)[:top]
    return {'n_samples': n, 'n_genes': len(keep),
            'hits': [(int(keep[i]), float(r[i]), pearson_pvalue(float(r[i]), n)) for i in order]}
