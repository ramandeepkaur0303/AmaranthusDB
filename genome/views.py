from functools import lru_cache
import os
import json
import random
import re
import shutil
import subprocess
import time
import csv
import base64
import xml.etree.ElementTree as ET
from pathlib import Path
from mimetypes import guess_type
from urllib.parse import quote

from django.shortcuts import render, get_object_or_404, redirect
from django.urls import reverse
from django.db.models import Q, Sum, Count
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from django.http import JsonResponse, HttpResponse, FileResponse, Http404, StreamingHttpResponse
from django.conf import settings
from django.views.decorators.clickjacking import xframe_options_sameorigin
from .jbrowse_config import assembly_file_path, build_jbrowse_config, jbrowse_assembly_name
from .models import Species, GenomeAssembly, Chromosome, Gene, GeneOrtholog, FunctionalAnnotation, GermplasmAccession, CDS, Exon, Transcript
from .sequence_utils import extract_sequence, extract_cds_sequence, translate_cds, assembly_has_fasta


BLAST_DB_CONFIG = {
    'nucl': {
        'directory': 'dbnucleotide',
        'all': ('amaranthdb_all_genomes', 'All_Nucleotide_DB'),
    },
    'prot': {
        'directory': 'protein',
        'all': ('amaranthdb_all_proteins', 'All_Proteins_DB'),
    },
}
BLAST_THREAD_COUNT = min(4, os.cpu_count() or 1)


def _blast_db_kind(program):
    return 'nucl' if program in ('blastn', 'tblastn', 'tblastx') else 'prot'


def _blast_species_basename(species_id, db_kind):
    suffix = 'genomes' if db_kind == 'nucl' else 'proteins'
    return f'species_{species_id}_{suffix}'


def _blast_db_files_exist(db_path, db_kind):
    if db_kind == 'nucl':
        alias_ext = '.nal'
        single_exts = ('.nhr', '.nin', '.nsq')
        volume_exts = ('.00.nhr', '.00.nin', '.00.nsq')
    else:
        alias_ext = '.pal'
        single_exts = ('.phr', '.pin', '.psq')
        volume_exts = ('.00.phr', '.00.pin', '.00.psq')

    return (
        os.path.exists(db_path + alias_ext)
        or all(os.path.exists(db_path + ext) for ext in single_exts)
        or all(os.path.exists(db_path + ext) for ext in volume_exts)
    )


def _blast_db_path(database_value, program):
    db_kind = _blast_db_kind(program)
    cfg = BLAST_DB_CONFIG[db_kind]
    blast_it_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'blast-it')
    db_dir = os.path.join(blast_it_dir, cfg['directory'])

    if database_value == 'all_genomes':
        basenames = cfg['all']
    elif database_value.startswith('sp_'):
        basenames = (_blast_species_basename(database_value.split('_', 1)[1], db_kind),)
    else:
        return None

    for basename in basenames:
        db_path = os.path.join(db_dir, basename)
        if _blast_db_files_exist(db_path, db_kind):
            return db_path
    return None


def _resolve_blast_executable(program):
    env_local = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        '.conda-env', 'bin', program
    )
    if os.path.exists(env_local):
        return env_local
    exe = shutil.which(program)
    if exe:
        return exe
    bundled = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        'blast-it', 'blast+', 'bin', program
    )
    if os.name == 'nt':
        bundled += '.exe'
    return bundled if os.path.exists(bundled) else None


def _blast_xml_summary(blast_xml):
    """Create the page's readable hit summary without launching BLAST again."""
    try:
        root = ET.fromstring(blast_xml)
    except ET.ParseError:
        return 'BLAST completed, but the result summary could not be parsed.'

    hits = root.findall('.//Iteration_hits/Hit')
    if not hits:
        return root.findtext('.//Iteration_message') or 'No hits found'

    lines = ['Hit\tE-value\tBit score\tIdentity\tAligned length']
    for hit in hits[:50]:
        hsp = hit.find('./Hit_hsps/Hsp')
        if hsp is None:
            continue
        aligned_length = hsp.findtext('Hsp_align-len', '0')
        identity_count = hsp.findtext('Hsp_identity', '0')
        try:
            identity = f'{(int(identity_count) / int(aligned_length)) * 100:.2f}%'
        except (TypeError, ValueError, ZeroDivisionError):
            identity = '-'
        lines.append('\t'.join([
            hit.findtext('Hit_def') or hit.findtext('Hit_id', 'Unknown hit'),
            hsp.findtext('Hsp_evalue', '-'),
            hsp.findtext('Hsp_bit-score', '-'),
            identity,
            aligned_length,
        ]))
    return '\n'.join(lines)


def species_list(request):
    species = Species.objects.annotate(
        assembly_count=Count('assemblies'),
        total_genes=Sum('assemblies__num_genes'),
    )
    context = {'species_list': species}
    return render(request, 'genome/species_list.html', context)


def _assembly_submission_groups(assemblies):
    """Group paired archive records and known external projects for display."""
    groups = {}
    assembly_projects = {
        'GCA_054443085.1': ('tuberculatus-haplotypes', 'Amaranthus_tuberculatus.genome.v01'),
        'GCA_054443075.1': ('tuberculatus-haplotypes', 'Amaranthus_tuberculatus.genome.v01'),
        'GCA_051800445.1': ('palmeri-haplotypes', 'Amaranthus_palmeri.genome.v01'),
        'GCA_051800465.1': ('palmeri-haplotypes', 'Amaranthus_palmeri.genome.v01'),
        'COGE_56882': ('male-wh', 'Male_WH assembly series'),
        'COGE_56678': ('male-wh', 'Male_WH assembly series'),
        'COGE_57896': ('male-wh', 'Male_WH assembly series'),
        'COGE_57427': ('hybridus-v1', 'Amaranthus_hybridus v1.0'),
        'COGE_57429': ('hybridus-v1', 'Amaranthus_hybridus v1.0'),
        'COGE_55760': ('palmeri-male-v1', 'BASF_male_scaffolds v1.1'),
    }

    for assembly in assemblies:
        paired = re.search(r'Paired accession:\s*([^;]+)', assembly.notes or '')
        if assembly.assembly_accession in assembly_projects:
            project_key, title = assembly_projects[assembly.assembly_accession]
            key = f'project:{project_key}'
        elif paired:
            accessions = sorted((assembly.assembly_accession, paired.group(1).strip()))
            key = f"paired:{'|'.join(accessions)}"
            title = f'{assembly.full_display_name} archive submission'
        elif assembly.assembly_accession.endswith('_LAB'):
            key = f"amaranthdb:{assembly.assembly_accession.split('_', 1)[0]}"
            title = ''
        else:
            key = f'assembly:{assembly.pk}'
            title = assembly.full_display_name

        group = groups.setdefault(key, {
            'title': title,
            'assemblies': [],
        })
        group['assemblies'].append(assembly)

    return list(groups.values())


def species_detail(request, pk):
    species = get_object_or_404(Species, pk=pk)
    assemblies = species.assemblies.all()
    context = {
        'species': species,
        'assembly_groups': _assembly_submission_groups(assemblies),
    }
    return render(request, 'genome/species_detail.html', context)


def species_wiki(request, pk):
    species = get_object_or_404(Species, pk=pk)
    assemblies = species.assemblies.all()
    context = {
        'species': species,
        'assemblies': assemblies,
    }
    return render(request, 'genome/species_wiki.html', context)


def assembly_detail(request, pk):
    assembly = get_object_or_404(GenomeAssembly, pk=pk)
    chromosomes = assembly.chromosomes.order_by('-length', 'name')
    context = {
        'assembly': assembly,
        'chromosomes': chromosomes,
    }
    return render(request, 'genome/assembly_detail.html', context)


def assembly_file_download(request, pk, file_type):
    assembly = get_object_or_404(GenomeAssembly, pk=pk)

    if file_type == 'genome':
        local_path = assembly.local_fasta_path
        remote_url = assembly.fasta_url
        fallback_name = f'{assembly.assembly_name}.genome.fa'
    elif file_type == 'gff3':
        local_path = assembly.local_gff3_path
        remote_url = assembly.gff3_url
        fallback_name = f'{assembly.assembly_name}.gff3'
    else:
        raise Http404('Unknown assembly file type.')

    if local_path and os.path.isfile(local_path):
        filename = os.path.basename(local_path) or fallback_name
        return FileResponse(
            open(local_path, 'rb'),
            as_attachment=True,
            filename=filename,
        )

    if remote_url:
        return redirect(remote_url)

    raise Http404('Requested assembly file is not available.')


def _annotation_query(query):
    """FunctionalAnnotation rows matching a search: exact annotation ID, words in annotation names, or GO term names."""
    from .models import GOTerm
    q = (query or '').strip()
    if not q:
        return FunctionalAnnotation.objects.none()
    cond = Q(accession__in={q, q.upper()})
    if len(q) >= 3:
        cond |= Q(description__icontains=q)
        go_ids = list(GOTerm.objects.filter(name__icontains=q).values_list('go_id', flat=True)[:5000])
        if go_ids:
            cond |= Q(source='GO', accession__in=go_ids)
    return FunctionalAnnotation.objects.filter(cond)


def _go_names(ids):
    from .models import GOTerm
    return dict(GOTerm.objects.filter(go_id__in=set(ids)).values_list('go_id', 'name'))


def gene_search(request):
    query = request.GET.get('q', '')
    species_id = request.GET.get('species', '')
    gene_type = request.GET.get('type', '')
    assembly_id = request.GET.get('assembly', '')
    chromosome_name = request.GET.get('chr', '')
    has_search = any((query, species_id, gene_type, assembly_id, chromosome_name))

    page_obj = None
    if has_search:
        genes = Gene.objects.select_related('assembly__species', 'chromosome')
        if query:
            genes = genes.filter(
                Q(gene_id__icontains=query) |
                Q(symbol__icontains=query) |
                Q(name__icontains=query) |
                Q(description__icontains=query) |
                Q(locus_tag__icontains=query) |
                Q(ncbi_gene_id__icontains=query) |
                Q(gene_id__in=_annotation_query(query).values('gene_id'))
            )
        if species_id:
            genes = genes.filter(assembly__species_id=species_id)
        if gene_type:
            genes = genes.filter(gene_type=gene_type)
        if assembly_id:
            genes = genes.filter(assembly_id=assembly_id)
        if chromosome_name:
            genes = genes.filter(chromosome__name__icontains=chromosome_name)

        paginator = Paginator(genes, 50)
        page = request.GET.get('page', 1)
        try:
            page_obj = paginator.page(page)
        except (PageNotAnInteger, EmptyPage):
            page_obj = paginator.page(1)

    query_dict = request.GET.copy()
    if 'page' in query_dict:
        del query_dict['page']

    # Only assemblies with loaded gene models (and their species) can return genes, so only those are offered.
    from django.db.models import Exists, OuterRef
    annotated = GenomeAssembly.objects.filter(Exists(Gene.objects.filter(assembly_id=OuterRef('pk'))))
    assemblies_all = sorted(annotated.select_related('species'), key=lambda a: a.full_display_name.lower())
    species_all = Species.objects.filter(pk__in=annotated.values('species_id')).order_by('name')
    context = {
        'page_obj': page_obj,
        'has_search': has_search,
        'query': query,
        'species_id': species_id,
        'gene_type': gene_type,
        'assembly_id': assembly_id,
        'chromosome_name': chromosome_name,
        'species_all': species_all,
        'assemblies_all': assemblies_all,
        'query_string': query_dict.urlencode(),
    }
    return render(request, 'genome/gene_search.html', context)


def gene_detail(request, gene_id):
    import re as _re
    gene = Gene.objects.select_related('assembly__species', 'chromosome').filter(gene_id=gene_id).first()
    if gene is None:
        # Haplotype assemblies that share source IDs are stored with a suffix (e.g. "_hap2") and keep
        # the published ID in locus_tag. Resolve a bare published ID to its gene, or let the user pick.
        matches = list(Gene.objects.filter(locus_tag=gene_id).values_list('gene_id', flat=True)[:2])
        if len(matches) == 1:
            return redirect('genome:gene_detail', gene_id=matches[0])
        if matches:
            from django.urls import reverse
            from urllib.parse import urlencode
            return redirect(f"{reverse('genome:gene_search')}?{urlencode({'q': gene_id})}")
        raise Http404('No gene matches the given ID.')
    annotations = gene.annotations.all()

    # Group annotations by source with parsed hyperlinks
    ann_grouped = {}
    go_names = _go_names(a.accession for a in annotations if a.source == 'GO')
    for ann in annotations:
        src = ann.source or 'Other'
        if src not in ann_grouped:
            ann_grouped[src] = []
        desc = ann.description or ''
        acc = ann.accession or ''
        full_text = f'{acc} {desc}'

        if src == 'GO':
            go_matches = _re.findall(r'(GO:\d+)', full_text)
            if go_matches:
                seen = set()
                for go_id in go_matches:
                    if go_id in seen:
                        continue
                    seen.add(go_id)
                    label = f'{go_id} {go_names[go_id]}' if go_id in go_names else go_id
                    ann_grouped[src].append({'text': label, 'url': f'https://amigo.geneontology.org/amigo/term/{go_id}', 'id': go_id})
            else:
                ann_grouped[src].append({'text': desc[:200] or acc, 'url': '', 'id': ''})
        elif src == 'KEGG':
            ko_matches = _re.findall(r'(K\d{5})', full_text)
            pathway_matches = _re.findall(r'(ko\d{5}|map\d{5})', full_text)
            ec_matches = _re.findall(r'(EC:[\d.]+)', full_text)
            if ko_matches:
                seen = set()
                for ko in ko_matches:
                    if ko in seen: continue
                    seen.add(ko)
                    ann_grouped[src].append({'text': desc[:200] if len(ko_matches) == 1 else ko, 'url': f'https://www.kegg.jp/entry/{ko}', 'id': ko})
            elif pathway_matches:
                for pw in pathway_matches:
                    ann_grouped[src].append({'text': pw, 'url': f'https://www.kegg.jp/pathway/{pw}', 'id': pw})
            elif ec_matches:
                for ec in ec_matches:
                    ann_grouped[src].append({'text': desc[:200], 'url': f'https://www.kegg.jp/entry/{ec.replace("EC:", "ec:")}', 'id': ec})
            else:
                ann_grouped[src].append({'text': desc[:200] or acc, 'url': f'https://www.kegg.jp/dbget-bin/www_bfind?{desc[:60]}', 'id': acc if acc != desc else ''})
        elif src == 'InterPro':
            ipr_matches = _re.findall(r'(IPR\d+)', full_text)
            if ipr_matches:
                for ipr in ipr_matches:
                    ann_grouped[src].append({'text': desc[:200] if len(ipr_matches) == 1 else ipr, 'url': f'https://www.ebi.ac.uk/interpro/entry/InterPro/{ipr}/', 'id': ipr})
            else:
                search_q = desc[:60] if desc and desc != 'NA' else ''
                ann_grouped[src].append({'text': desc[:200] if desc and desc != 'NA' else acc, 'url': f'https://www.ebi.ac.uk/interpro/search/text/{search_q}/' if search_q else '', 'id': ''})
        elif src == 'Pfam':
            pf_matches = _re.findall(r'(PF\d+)', full_text)
            if pf_matches:
                for pf in pf_matches:
                    ann_grouped[src].append({'text': desc[:200] if len(pf_matches) == 1 else pf, 'url': f'https://www.ebi.ac.uk/interpro/entry/pfam/{pf}/', 'id': pf})
            else:
                search_q = desc[:60] if desc and desc != 'NA' else ''
                ann_grouped[src].append({'text': desc[:200] if desc and desc != 'NA' else acc, 'url': f'https://www.ebi.ac.uk/interpro/search/text/{search_q}/' if search_q else '', 'id': ''})
        elif src == 'NCBI':
            if acc.startswith('GeneID:'):
                url = f'https://www.ncbi.nlm.nih.gov/gene/{acc.split(":", 1)[1]}'
            else:
                url = f'https://www.ncbi.nlm.nih.gov/protein/{acc}' if acc else ''
            ann_grouped[src].append({'text': desc[:200] or acc, 'url': url, 'id': acc})
        elif src == 'SwissProt':
            gn_matches = _re.findall(r'GN=(\S+)', desc)
            uniprot_acc = _re.search(r'([OPQ][0-9][A-Z0-9]{3}[0-9]|[A-NR-Z][0-9]([A-Z][A-Z0-9]{2}[0-9]){1,2})', acc)
            if uniprot_acc:
                url = f'https://www.uniprot.org/uniprot/{uniprot_acc.group(1)}'
            elif acc and acc != desc:
                url = f'https://www.uniprot.org/uniprotkb?query={acc}'
            else:
                url = ''
            ann_grouped[src].append({'text': desc[:200], 'url': url, 'id': gn_matches[0] if gn_matches else (acc if acc and acc != desc else '')})
        elif src == 'NR':
            ncbi_acc = _re.search(r'([A-Z]{2}_?\d+\.?\d*)', acc)
            url = f'https://www.ncbi.nlm.nih.gov/protein/{ncbi_acc.group(1)}' if ncbi_acc else (f'https://www.ncbi.nlm.nih.gov/protein/?term={acc}' if acc else '')
            ann_grouped[src].append({'text': desc[:200], 'url': url, 'id': acc if acc and acc != desc else ''})
        else:
            ann_grouped[src].append({'text': desc[:200] or acc, 'url': '', 'id': acc if acc != desc else ''})

    # Expression data for this gene
    expression_data = []
    de_data = []
    chart_labels_json = '[]'
    chart_values_json = '[]'
    try:
        from .models import GeneExpression
        import json
        expr_qs = GeneExpression.objects.filter(gene=gene).select_related('sample')
        for ge in expr_qs:
            val = ge.fpkm if hasattr(ge, 'fpkm') else (ge.tpm if hasattr(ge, 'tpm') else 0)
            expression_data.append({
                'sample': ge.sample.name,
                'tissue': getattr(ge.sample, 'tissue', ''),
                'cultivar': getattr(ge.sample, 'condition', ''),
                'tpm': val or 0,
            })
        if expression_data:
            chart_labels_json = json.dumps([e['sample'] for e in expression_data])
            chart_values_json = json.dumps([e['tpm'] for e in expression_data])
    except Exception:
        pass

    # Build sequence data for the extraction panel
    gene_len = gene.end - gene.start + 1
    upstream_len = int(request.GET.get('upstream', 2000))
    downstream_len = int(request.GET.get('downstream', 2000))
    upstream_start = max(1, gene.start - upstream_len)
    downstream_end = gene.end + downstream_len

    # Neighboring genes on same chromosome (for context)
    neighbors = []
    if gene.chromosome:
        neighbors = Gene.objects.filter(
            chromosome=gene.chromosome,
            start__gte=gene.start - 50000,
            end__lte=gene.end + 50000,
        ).exclude(gene_id=gene.gene_id).select_related('assembly__species')[:10]

    # Extract real sequences if indexed FASTA is available
    has_fasta = assembly_has_fasta(gene.assembly)
    genomic_seq = ''
    cds_seq = ''
    protein_seq = ''
    upstream_seq = ''
    downstream_seq = ''
    if has_fasta and gene.chromosome:
        chr_name = gene.chromosome.name
        genomic_seq = extract_sequence(gene.assembly, chr_name, gene.start, gene.end, gene.strand)
        cds_seq = extract_cds_sequence(gene.assembly, gene)
        if cds_seq:
            protein_seq = translate_cds(cds_seq)
        upstream_seq = extract_sequence(gene.assembly, chr_name, upstream_start, gene.start - 1, gene.strand)
        downstream_seq = extract_sequence(gene.assembly, chr_name, gene.end + 1, downstream_end, gene.strand)

    context = {
        'gene': gene,
        'annotations': annotations,
        'ann_grouped': ann_grouped,
        'expression_data': expression_data,
        'de_data': de_data,
        'chart_labels_json': chart_labels_json,
        'chart_values_json': chart_values_json,
        'gene_len': gene_len,
        'upstream_start': upstream_start,
        'upstream_len': upstream_len,
        'downstream_end': downstream_end,
        'downstream_len': downstream_len,
        'neighbors': neighbors,
        'has_fasta': has_fasta,
        'genomic_seq': genomic_seq,
        'cds_seq': cds_seq,
        'protein_seq': protein_seq,
        'upstream_seq': upstream_seq,
        'downstream_seq': downstream_seq,
        'atlas_expression': _atlas_expression(gene),
        'region': _gene_region(gene),
        'structure': _gene_structure(gene),
    }
    return render(request, 'genome/gene_detail.html', context)


def _gene_structure(gene, max_transcripts=8):
    """Exons and CDS of the gene's transcripts, exactly as in the annotation (primary transcript first)."""
    txs = list(gene.transcripts.order_by('-is_primary', 'transcript_id')
               .prefetch_related('exons', 'cds_regions')[:max_transcripts])
    if not txs:
        # Some annotations (e.g. NCBI RefSeq pseudogenes) attach exons directly to the gene.
        direct = sorted([e.start, e.end] for e in gene.direct_exons.all())
        if not direct:
            return None
        return {'start': gene.start, 'end': gene.end, 'strand': gene.strand, 'n_transcripts': 0,
                'direct': True, 'gene_type': gene.gene_type,
                'transcripts': [{'id': gene.gene_id, 'type': '', 'start': gene.start, 'end': gene.end,
                                 'exons': direct, 'cds': []}]}
    return {'start': gene.start, 'end': gene.end, 'strand': gene.strand,
            'n_transcripts': gene.transcripts.count(),
            'transcripts': [{'id': tx.transcript_id, 'type': tx.transcript_type, 'start': tx.start, 'end': tx.end,
                             'exons': sorted([e.start, e.end] for e in tx.exons.all()),
                             'cds': sorted([c.start, c.end] for c in tx.cds_regions.all())} for tx in txs]}


def _gene_region(gene, max_genes=40):
    """The gene and its neighbours on the same sequence, with CDS pieces, for the region viewer."""
    if not gene.chromosome_id:
        return None
    pad = max((gene.end - gene.start) * 3, 30000)
    lo, hi = max(1, gene.start - pad), gene.end + pad
    if gene.chromosome and gene.chromosome.length:
        hi = min(hi, gene.chromosome.length)
    genes = list(Gene.objects.filter(chromosome_id=gene.chromosome_id, end__gte=lo, start__lte=hi)
                 .order_by('start').only('gene_id', 'start', 'end', 'strand', 'symbol')[:max_genes])
    cds = {}
    for g, s, e in CDS.objects.filter(transcript__gene__in=genes).values_list('transcript__gene__gene_id', 'start', 'end'):
        cds.setdefault(g, []).append([s, e])
    # Exons attached directly to a gene (no transcript, e.g. RefSeq pseudogenes)
    direct = {}
    for g, s, e in Exon.objects.filter(gene__in=genes, transcript__isnull=True).values_list('gene__gene_id', 'start', 'end'):
        direct.setdefault(g, []).append([s, e])
    return {'chrom': gene.chromosome.name, 'start': lo, 'end': hi,
            'genes': [{'id': g.gene_id, 'start': g.start, 'end': g.end, 'strand': g.strand,
                       'cds': sorted(cds.get(g.gene_id, [])), 'exons': sorted(direct.get(g.gene_id, [])),
                       'self': g.pk == gene.pk} for g in genes]}


def _atlas_expression(gene):
    from . import expression_data as ED
    try:
        return ED.gene_expression_summary(gene)
    except Exception:  # expression files missing or unreadable: the gene page must still load
        return []


def downloads(request):
    species = Species.objects.prefetch_related('assemblies').all()
    files = _published_sequence_files()
    context = {'species_list': species,
               'protein_ids': {k for k, v in files.items() if v.get('protein')},
               'cds_ids': {k for k, v in files.items() if v.get('cds')}}
    return render(request, 'genome/downloads.html', context)


def statistics(request):
    species_list = Species.objects.annotate(
        assembly_count=Count('assemblies'),
        total_genes=Sum('assemblies__num_genes'),
    )
    total_species = species_list.count()
    total_assemblies = GenomeAssembly.objects.count()
    total_genes = Gene.objects.count()
    total_chromosomes = Chromosome.objects.count()

    context = {
        'species_list': species_list,
        'total_species': total_species,
        'total_assemblies': total_assemblies,
        'total_genes': total_genes,
        'total_chromosomes': total_chromosomes,
    }
    return render(request, 'genome/statistics.html', context)


def blast_tool(request):
    assemblies = list(
        GenomeAssembly.objects.select_related('species')
        .filter(local_fasta_path__gt='')
        .order_by('species__name', 'assembly_name')
    )
    for assembly in assemblies:
        assembly.blast_available = assembly_has_fasta(assembly)
        assembly.blast_has_annotation = bool(assembly.num_genes)

    blast_species_ids = sorted({assembly.species_id for assembly in assemblies if assembly.blast_available})
    species = list(Species.objects.filter(pk__in=blast_species_ids).order_by('name'))
    for sp in species:
        sp.blast_database_value = f'sp_{sp.pk}'
    context = {
        'species_list': species,
        'blast_assemblies': assemblies,
        # Exact local genome lookups should retain repeat-rich regions unless
        # the user explicitly requests conventional low-complexity masking.
        'mask_low_complexity': False,
        'selected_blast_task': 'megablast',
    }

    if request.method == 'POST':
        query_seq = request.POST.get('sequence', '').strip()
        uploaded = request.FILES.get('queryfile')
        program = request.POST.get('program', 'blastn')
        blast_task = request.POST.get('blast_task', 'megablast')
        if blast_task not in {'megablast', 'blastn', 'dc-megablast'}:
            blast_task = 'megablast'
        database = request.POST.get('database', 'all_genomes')
        evalue = request.POST.get('evalue', '1e-5')
        mask_low_complexity = request.POST.get('mask_low_complexity') == 'on'
        context.update({
            'query_seq': query_seq,
            'selected_program': program,
            'selected_blast_task': blast_task,
            'selected_database': database,
            'selected_evalue': evalue,
        })

        if uploaded:
            query_seq = uploaded.read().decode('utf-8', errors='replace')
            context['query_seq'] = query_seq

        if not query_seq:
            context['error'] = 'Please enter a query sequence or upload a FASTA file.'
            return render(request, 'genome/blast.html', context)

        job_id = f"{int(time.time())}{random.randint(10, 99)}"
        data_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'blast-it', 'data')
        os.makedirs(data_dir, exist_ok=True)

        query_path = os.path.join(data_dir, f"{job_id}.blastinput.txt")
        with open(query_path, 'w') as f:
            f.write(query_seq)

        xml_out = os.path.join(data_dir, f"{job_id}.xml")
        blast_cmd = _resolve_blast_executable(program)
        if not blast_cmd:
            context['error'] = (
                f'BLAST executable "{program}" is not installed on this server. '
                'Install NCBI BLAST+ and rebuild the local BLAST databases.'
            )
            return render(request, 'genome/blast.html', context)

        db_path = _blast_db_path(database, program)
        if not db_path:
            context['error'] = (
                'The requested BLAST database was not found. '
                'Build the local BLAST databases before running searches.'
            )
            return render(request, 'genome/blast.html', context)

        cmd_common = [
            blast_cmd, '-query', query_path, '-db', db_path,
            '-evalue', evalue, '-max_target_seqs', '50',
            '-num_threads', str(BLAST_THREAD_COUNT),
        ]
        if program == 'blastn':
            cmd_common += ['-task', blast_task]
        # DUST masks low-complexity nucleotide query regions. It is a blastn
        # option, so do not pass it to translated search programs.
        if program == 'blastn' and not mask_low_complexity:
            cmd_common += ['-dust', 'no']
        xml_proc = subprocess.run(
            cmd_common + ['-out', xml_out, '-outfmt', '5'],
            capture_output=True,
            text=True,
            timeout=300,
        )
        if xml_proc.returncode != 0:
            error_parts = [xml_proc.stderr.strip()] if xml_proc.stderr.strip() else []
            context['error'] = 'BLAST search failed.'
            if error_parts:
                context['error'] += ' ' + ' '.join(error_parts[:2])
            return render(request, 'genome/blast.html', context)

        # Read results
        blast_xml = ''
        if os.path.exists(xml_out):
            with open(xml_out) as f:
                blast_xml = f.read()
        blast_output = _blast_xml_summary(blast_xml)

        context['blast_output'] = blast_output
        context['blast_xml'] = blast_xml
        context['job_id'] = job_id
        context['query_seq'] = query_seq
        context['mask_low_complexity'] = mask_low_complexity
        return render(request, 'genome/blast_result.html', context)

    return render(request, 'genome/blast.html', context)


def api_species(request):
    species = Species.objects.annotate(
        assembly_count=Count('assemblies'),
    ).values('id', 'name', 'common_name', 'family', 'order', 'clade', 'assembly_count')
    return JsonResponse(list(species), safe=False)


def _mcscan_app_data_status(app_name):
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    app_dir = os.path.join(base_dir, 'static', app_name)
    data_dir = os.path.join(base_dir, 'static', 'synteny-data')
    list_path = os.path.join(data_dir, 'pairs.txt')

    listed_pairs = []
    if os.path.exists(list_path):
        with open(list_path, encoding='utf-8') as handle:
            listed_pairs = [
                line.strip()[:-len('.collinearity')]
                if line.strip().endswith('.collinearity')
                else line.strip()
                for line in handle
                if line.strip()
            ]

    if os.path.isdir(data_dir):
        filenames = os.listdir(data_dir)
        gff_pairs = {
            os.path.splitext(name)[0]
            for name in filenames
            if name.endswith('.gff')
        }
        collinearity_pairs = {
            name[:-len('.collinearity')]
            for name in filenames
            if name.endswith('.collinearity')
        }
    else:
        gff_pairs = set()
        collinearity_pairs = set()

    ready_pairs = sorted(gff_pairs & collinearity_pairs)
    listed_pair_names = sorted(set(listed_pairs))
    missing_listed_pairs = sorted(
        pair for pair in listed_pair_names
        if pair not in ready_pairs
    )

    return {
        'app_exists': os.path.exists(os.path.join(app_dir, 'index.html')),
        'data_dir': data_dir,
        'data_dir_exists': os.path.isdir(data_dir),
        'list_exists': os.path.exists(list_path),
        'listed_pair_count': len(listed_pair_names),
        'gff_count': len(gff_pairs),
        'collinearity_count': len(collinearity_pairs),
        'ready_pair_count': len(ready_pairs),
        'ready_pairs_preview': ready_pairs[:8],
        'missing_listed_count': len(missing_listed_pairs),
        'missing_listed_preview': missing_listed_pairs[:8],
        'is_ready': bool(ready_pairs),
    }


def _dotplot_data_status():
    return _mcscan_app_data_status('dotplot-app')


def _riparian_data_status():
    return _mcscan_app_data_status('riparian-app')


def _format_fasta_record(header, sequence, width=80):
    sequence = (sequence or '').strip()
    if not sequence:
        return header
    lines = [header]
    lines.extend(sequence[i:i + width] for i in range(0, len(sequence), width))
    return '\n'.join(lines)


def dotplot_viewer(request):
    species = Species.objects.all()
    context = {
        'species_list': species,
        'dotplot_status': _dotplot_data_status(),
    }
    return render(request, 'genome/dotplot_viewer.html', context)


def jbrowse(request):
    assemblies = []
    for assembly in GenomeAssembly.objects.select_related('species').order_by('species__name', 'assembly_name'):
        fasta_path = assembly_file_path(assembly, 'fasta')
        fai_path = assembly_file_path(assembly, 'fai')
        gff3_path = assembly_file_path(assembly, 'gff3')
        assembly.jbrowse_name = jbrowse_assembly_name(assembly)
        assembly.jbrowse_available = bool(
            fasta_path and fai_path and os.path.exists(fasta_path) and os.path.exists(fai_path)
        )
        assembly.jbrowse_has_annotation = bool(gff3_path and os.path.exists(gff3_path))
        assemblies.append(assembly)
    context = {'assemblies': assemblies}
    return render(request, 'genome/jbrowse.html', context)


def jbrowse_config(request):
    assemblies = GenomeAssembly.objects.select_related('species').all()
    return JsonResponse(build_jbrowse_config(assemblies))


def jbrowse_assembly_file(request, pk, file_type):
    assembly = get_object_or_404(GenomeAssembly, pk=pk)
    file_path = assembly_file_path(assembly, file_type)
    if not file_path or not os.path.exists(file_path):
        raise Http404('Assembly file not found.')

    file_size = os.path.getsize(file_path)
    content_type = 'text/plain' if file_type in ('fai', 'gff3', 'aliases') else 'application/octet-stream'
    range_header = request.headers.get('Range', '')

    if range_header.startswith('bytes='):
        byte_range = range_header.removeprefix('bytes=').split(',', 1)[0]
        start_text, _, end_text = byte_range.partition('-')
        try:
            start = int(start_text) if start_text else 0
            end = int(end_text) if end_text else file_size - 1
        except ValueError:
            start, end = 0, file_size - 1

        start = max(0, min(start, file_size - 1))
        end = max(start, min(end, file_size - 1))
        length = end - start + 1
        with open(file_path, 'rb') as handle:
            handle.seek(start)
            data = handle.read(length)
        response = HttpResponse(data, status=206, content_type=content_type)
        response['Content-Range'] = f'bytes {start}-{end}/{file_size}'
        response['Content-Length'] = str(length)
    else:
        response = FileResponse(open(file_path, 'rb'), content_type=content_type)
        response['Content-Length'] = str(file_size)

    response['Accept-Ranges'] = 'bytes'
    return response


def sequence_fetch(request):
    species = Species.objects.prefetch_related('assemblies').all()
    assemblies = GenomeAssembly.objects.select_related('species').order_by('species__name', 'assembly_name')
    result = None
    error = None
    form_values = {
        'fetch_type': 'region',
        'species': '',
        'assembly': '',
        'seq_type': 'genome',
        'chrom': '',
        'start': '',
        'end': '',
        'gene_ids': '',
    }

    if request.method == 'POST':
        fetch_type = request.POST.get('fetch_type', 'region')
        species_id = request.POST.get('species', '')
        assembly_id = request.POST.get('assembly', '')
        seq_type = request.POST.get('seq_type', 'genome')
        form_values.update({
            'fetch_type': fetch_type,
            'species': species_id,
            'assembly': assembly_id,
            'seq_type': seq_type,
            'chrom': request.POST.get('chrom', '').strip(),
            'start': request.POST.get('start', '').strip(),
            'end': request.POST.get('end', '').strip(),
            'gene_ids': request.POST.get('gene_ids', ''),
        })

        assembly = None
        if assembly_id:
            assembly = GenomeAssembly.objects.filter(pk=assembly_id).first()
        elif species_id:
            assembly = (
                GenomeAssembly.objects
                .filter(species_id=species_id, local_fasta_path__gt='')
                .order_by('-is_reference', 'assembly_name')
                .first()
            )

        if fetch_type == 'region':
            chrom = form_values['chrom']
            start = form_values['start']
            end = form_values['end']
            if not assembly:
                error = 'Please select an assembly.'
            elif not chrom or not start or not end:
                error = 'Please provide chromosome, start, and end positions.'
            else:
                try:
                    start_i = int(start)
                    end_i = int(end)
                    if start_i < 1 or end_i < start_i:
                        raise ValueError
                except ValueError:
                    error = 'Please provide valid 1-based coordinates with end greater than or equal to start.'
                if not error:
                    seq = ''
                    note = 'No indexed FASTA available for this assembly.'
                    if assembly_has_fasta(assembly):
                        seq = extract_sequence(assembly, chrom, start_i, end_i)
                        note = f'{len(seq)} bp extracted.' if seq else 'Chromosome not found in FASTA index.'
                    header = f'>{assembly.assembly_accession or assembly.assembly_name}|{chrom}:{start_i}-{end_i}'
                    fasta = _format_fasta_record(header, seq) if seq else header
                    result = {
                        'fasta': fasta,
                        'note': note,
                    }

        elif fetch_type == 'gene_list':
            gene_ids_raw = form_values['gene_ids']
            gene_ids = [g.strip() for g in gene_ids_raw.replace(',', '\n').split('\n') if g.strip()]
            if not gene_ids:
                error = 'Please provide at least one gene ID.'
            else:
                genes = (
                    Gene.objects
                    .filter(gene_id__in=gene_ids)
                    .select_related('assembly', 'chromosome')
                    .prefetch_related('transcripts__cds_regions')
                )
                gene_map = {gene.gene_id: gene for gene in genes}
                fasta_records = []
                missing = []
                unavailable = []

                for gene_id in gene_ids:
                    gene = gene_map.get(gene_id)
                    if not gene:
                        missing.append(gene_id)
                        continue
                    seq = ''
                    label = seq_type
                    if not assembly_has_fasta(gene.assembly):
                        unavailable.append(gene_id)
                        continue
                    if seq_type == 'cds':
                        seq = extract_cds_sequence(gene.assembly, gene)
                    elif seq_type == 'pep':
                        cds = extract_cds_sequence(gene.assembly, gene)
                        seq = translate_cds(cds) if cds else ''
                        label = 'protein'
                    else:
                        if gene.chromosome:
                            seq = extract_sequence(gene.assembly, gene.chromosome.name, gene.start, gene.end, gene.strand)
                    if seq:
                        location = f'{gene.chromosome.name}:{gene.start}-{gene.end}({gene.strand})' if gene.chromosome else ''
                        header = f'>{gene.gene_id} {label} {gene.assembly.assembly_accession or gene.assembly.assembly_name} {location}'.strip()
                        fasta_records.append(_format_fasta_record(header, seq))
                    else:
                        unavailable.append(gene_id)

                note_parts = [f'{len(fasta_records)} sequence(s) extracted.']
                if missing:
                    note_parts.append(f'{len(missing)} gene ID(s) not found.')
                if unavailable:
                    note_parts.append(f'{len(unavailable)} gene(s) had no extractable {seq_type} sequence.')
                result = {
                    'fasta': '\n'.join(fasta_records),
                    'note': ' '.join(note_parts),
                }

    context = {
        'species_list': species,
        # only assemblies whose genome FASTA is available locally can be fetched from
        'assemblies': sorted([asm for asm in assemblies if assembly_has_fasta(asm)],
                             key=lambda a: a.full_display_name.lower()),
        'result': result,
        'error': error,
        'form_values': form_values,
    }
    return render(request, 'genome/sequence_fetch.html', context)


def gene_id_converter(request):
    from django.db.models import Prefetch
    # only assemblies with loaded gene models can be converted (ortholog mappings exist between them)
    annotated = GenomeAssembly.objects.filter(genes__isnull=False).distinct().order_by('assembly_name')
    species = Species.objects.prefetch_related(Prefetch('assemblies', queryset=annotated)).all()
    converter_assemblies = sorted(annotated.select_related('species'), key=lambda a: a.full_display_name.lower())
    results = None
    error = None
    form_values = {
        'gene_ids': '',
        'source_version': '',
        'target_version': '',
    }

    if request.method == 'POST':
        gene_ids_raw = request.POST.get('gene_ids', '')
        source_version = request.POST.get('source_version', '')
        target_version = request.POST.get('target_version', '')
        form_values.update({
            'gene_ids': gene_ids_raw,
            'source_version': source_version,
            'target_version': target_version,
        })
        gene_ids = [g.strip() for g in gene_ids_raw.replace(',', '\n').split('\n') if g.strip()]

        if gene_ids and source_version and target_version:
            results = []
            source_assembly = GenomeAssembly.objects.filter(pk=source_version).first()
            target_assembly = GenomeAssembly.objects.filter(pk=target_version).first()
            if not source_assembly or not target_assembly:
                error = 'Please select valid source and target assemblies.'
            else:
                same_assembly = source_assembly.pk == target_assembly.pk
                for gid in gene_ids:
                    source_gene = (
                        Gene.objects
                        .filter(assembly=source_assembly)
                        .filter(
                            Q(gene_id=gid) |
                            Q(symbol=gid) |
                            Q(locus_tag=gid) |
                            Q(ncbi_gene_id=gid)
                        )
                        .first()
                    )
                    target_gene = None
                    targets = []
                    status = 'Not found'
                    note = 'Input ID was not found in the selected source assembly.'
                    matched_by = '-'

                    if source_gene and same_assembly:
                        target_gene = source_gene
                        status = 'Mapped'
                        note = 'Resolved within the same assembly.'
                        matched_by = 'source identifier'
                    elif source_gene:
                        # Every ortholog in the target assembly (both stored directions), not just the first.
                        rel_label = {'ortholog_one2one': '1:1', 'ortholog_one2many': '1 to many',
                                     'ortholog_many2one': 'many to 1', 'ortholog_many2many': 'many to many'}
                        pairs = [(o.gene_b, o.relation, o.method) for o in GeneOrtholog.objects
                                 .filter(gene_a=source_gene, gene_b__assembly=target_assembly).select_related('gene_b')]
                        pairs += [(o.gene_a, o.relation, o.method) for o in GeneOrtholog.objects
                                  .filter(gene_b=source_gene, gene_a__assembly=target_assembly).select_related('gene_a')]
                        seen = {}
                        for g, rel, meth in pairs:
                            seen.setdefault(g.gene_id, (g, rel, meth))
                        targets = sorted(seen.values(), key=lambda x: x[0].gene_id)
                        if targets:
                            target_gene = targets[0][0]
                            status = 'Mapped'
                            rel = rel_label.get(targets[0][1], targets[0][1])
                            note = f'Ortholog ({rel})' + (f', {len(targets)} genes in target' if len(targets) > 1 else '') + '.'
                            matched_by = targets[0][2] or 'ortholog'
                        else:
                            status = 'No mapping'
                            note = 'No ortholog in the selected target assembly.'

                    results.append({
                        'source_id': gid,
                        'source_gene_id': source_gene.gene_id if source_gene else '-',
                        'target_id': target_gene.gene_id if target_gene else '-',
                        'target_ids': [x[0].gene_id for x in targets] if (source_gene and not same_assembly and targets)
                                      else ([target_gene.gene_id] if target_gene else []),
                        'symbol': source_gene.symbol if source_gene else '-',
                        'matched_by': matched_by,
                        'note': note,
                        'status': status,
                    })
        else:
            error = 'Please provide gene IDs and select source/target versions.'

    context = {
        'converter_assemblies': converter_assemblies,
        'species_list': species,
        'results': results,
        'error': error,
        'form_values': form_values,
    }
    return render(request, 'genome/gene_id_converter.html', context)


def pathway_search(request):
    from django.db.models import Exists, OuterRef
    """Search genes by functional annotation (GO, InterPro, PANTHER, Swiss-Prot / NCBI best hits) or description."""
    query = request.GET.get('q', '').strip()
    species_id = request.GET.get('species', '')
    page_obj, rows = None, []
    if query:
        ann = _annotation_query(query)
        genes = (Gene.objects.select_related('assembly__species')
                 .filter(Q(gene_id__in=ann.values('gene_id')) | Q(description__icontains=query))
                 .order_by('assembly__species__name', 'gene_id'))
        if species_id:
            genes = genes.filter(assembly__species_id=species_id)
        page_obj = Paginator(genes, 50).get_page(request.GET.get('page'))
        ids = [g.gene_id for g in page_obj]
        hits = {}
        for gid, src, acc, desc in ann.filter(gene_id__in=ids).values_list('gene_id', 'source', 'accession', 'description'):
            hits.setdefault(gid, []).append([src, acc, desc])
        names = _go_names(acc for lst in hits.values() for src, acc, d in lst if src == 'GO')
        for g in page_obj:
            matched = []
            for src, acc, desc in hits.get(g.gene_id, [])[:4]:
                matched.append({'source': src, 'accession': acc, 'name': names.get(acc, '') if src == 'GO' else (desc or '')})
            rows.append({'gene': g, 'matched': matched, 'more': max(0, len(hits.get(g.gene_id, [])) - 4)})
    query_dict = request.GET.copy()
    query_dict.pop('page', None)
    context = {
        'query': query, 'species_id': species_id, 'page_obj': page_obj, 'rows': rows,
        'species_all': Species.objects.filter(pk__in=GenomeAssembly.objects.filter(
            Exists(Gene.objects.filter(assembly_id=OuterRef('pk')))).values('species_id')).order_by('name'),
        'query_string': query_dict.urlencode(),
    }
    return render(request, 'genome/pathway_search.html', context)


def _expression_studies():
    return {
        'GSE243128': {'accession': 'GSE243128', 'title': 'Tembotrione response in A. palmeri', 'species': 'A. palmeri', 'matrix': 'GSE243128/GSE243128_Normalized_counts.csv.gz', 'soft': 'GSE243128/GSE243128_family.soft.gz', 'value_type': 'Normalized counts', 'samples': 72, 'source_url': 'https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE243128', 'bioproject': 'PRJNA1016406', 'id_source': 'A. palmeri male genome v1.1 (CoGe genome id 55760; Montgomery et al. 2020)', 'id_format': 'gene IDs, e.g. MAKER_03093', 'value_scale': 'linear', 'assembly_id': 45, 'id_mapping': True, 'mapping_note': 'Gene IDs (MAKER_…) come from the male A. palmeri v1.1 annotation on CoGe (genome id 55760; Montgomery et al. 2020). They are linked to IWGC A. palmeri hap1 genes by protein similarity (DIAMOND reciprocal best hits): 1:1 matches have ≥95% identity over ≥80% of both proteins; partial matches are v1.1 genes that cover only part of a hap1 gene (≥95% identity over ≥80% of the v1.1 protein), e.g. genes split into pieces in v1.1. Unmatched IDs are not linked.', 'note': 'Resistant and susceptible plants, 0, 6, and 12 h after treatment.', 'citation': 'Rigon CAG, Küpper A, Sparks C, et al. (2025) Function of cytochrome P450 CYP72A1182 in metabolic herbicide resistance evolution in Amaranthus palmeri populations. Journal of Experimental Botany 76(10):2891-2907', 'citation_url': 'https://doi.org/10.1093/jxb/eraf114'},
        'GSE326567': {'accession': 'GSE326567', 'title': 'Herbicide-response transcriptome in A. palmeri', 'species': 'A. palmeri', 'matrix': 'GSE326567/GSE326567_raw_counts_star.csv.gz', 'soft': 'GSE326567/GSE326567_family.soft.gz', 'value_type': 'STAR raw counts', 'samples': 48, 'source_url': 'https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE326567', 'bioproject': 'PRJNA1445906', 'id_source': 'A. palmeri Hap1, IWGC (Raiyemo et al. 2025; GenBank JBEFMX000000000)', 'id_format': 'transcript IDs, e.g. AmaPaChr01Ag000020-mRNA-1', 'value_scale': 'linear', 'assembly_id': 45, 'mapping_note': 'Transcript IDs are from the IWGC A. palmeri hap1 annotation loaded in AmaranthusDB and link directly to gene pages.', 'note': 'Study IDs are retained exactly as submitted, including transcript suffixes.', 'citation': 'Singh R, Kumam Y, Mahey M, et al. (2026) Deciphering metabolic resistance to multiple herbicides in Amaranthus palmeri via transcriptome analysis. Pest Management Science (early view)', 'citation_url': 'https://doi.org/10.1002/ps.71345'},
        'GSE288330_Ahybridus': {'accession': 'GSE288330', 'title': 'Abiotic stress response in A. hybridus', 'species': 'A. hybridus', 'organism': 'Amaranthus hybridus', 'bioproject': 'PRJNA1216948', 'id_source': 'De novo A. hybridus transcriptome assembled by the authors (Trinity v2.1.1)', 'id_format': 'transcript IDs, e.g. Ahybridus_DN10002_c0_g1_i1', 'value_scale': 'linear', 'mapping_note': 'IDs (…_DN…_c…_g…_i…) are transcripts from the authors\' own de novo (Trinity) assembly, not from a genome annotation, so they cannot be linked to database genes.', 'matrix': 'GSE288330/GSE288330_Raw_Counts_AhybrEs.txt.gz', 'soft': 'GSE288330/GSE288330_family.soft.gz', 'value_type': 'Raw counts', 'samples': 9, 'source_url': 'https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE288330', 'note': 'Leaf samples under control, salt, and drought conditions.', 'citation': 'Barba de la Rosa AP, Cetz J, Bojórquez-Velázquez E, et al. (2026) Transcriptome and metabolite profiles reveal differential molecular responses of wild and cultivated amaranth species to water deficit and salt stress. Planta 263(3):59', 'citation_url': 'https://doi.org/10.1007/s00425-026-04927-x'},
        'GSE288330_Ahypochondriacus': {'accession': 'GSE288330', 'title': 'Abiotic stress response in A. hypochondriacus', 'species': 'A. hypochondriacus', 'organism': 'Amaranthus hypochondriacus', 'bioproject': 'PRJNA1216948', 'id_source': 'De novo A. hypochondriacus (cv. Nutrisol) transcriptome assembled by the authors (Trinity v2.1.1)', 'id_format': 'transcript IDs, e.g. AhypoNutrisol_DN10000_c0_g1_i1', 'value_scale': 'linear', 'mapping_note': 'IDs (…_DN…_c…_g…_i…) are transcripts from the authors\' own de novo (Trinity) assembly, not from a genome annotation, so they cannot be linked to database genes.', 'matrix': 'GSE288330/GSE288330_Raw_Counts_AhypoEs.txt.gz', 'soft': 'GSE288330/GSE288330_family.soft.gz', 'value_type': 'Raw counts', 'samples': 9, 'source_url': 'https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE288330', 'note': 'Leaf samples under control, salt, and drought conditions.', 'citation': 'Barba de la Rosa AP, Cetz J, Bojórquez-Velázquez E, et al. (2026) Transcriptome and metabolite profiles reveal differential molecular responses of wild and cultivated amaranth species to water deficit and salt stress. Planta 263(3):59', 'citation_url': 'https://doi.org/10.1007/s00425-026-04927-x'},
        'GSE331525': {'accession': 'GSE331525', 'title': 'Seed-development expression in A. hypochondriacus', 'species': 'A. hypochondriacus', 'matrix': 'GSE331525/GSE331525_Normcounts_amaranthSeeds.tab.gz', 'soft': 'GSE331525/GSE331525_family.soft.gz', 'value_type': 'Normalized expression', 'samples': 5, 'source_url': 'https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE331525', 'bioproject': 'PRJNA1468526', 'id_source': 'A. hypochondriacus v2.1 (Phytozome genome ID 459; Lightfoot et al. 2017)', 'id_format': 'gene IDs, e.g. AH023784.v2.1', 'value_scale': 'log', 'column_strip': r'^X\d+\.', 'assembly_id': 9, 'id_mapping': True, 'mapping_note': 'Gene IDs (AH…v2.1) come from the A. hypochondriacus v2.1 annotation (Phytozome genome 459; Lightfoot et al. 2017). They are linked to Ahyp v3 genes by protein similarity (DIAMOND reciprocal best hits): 1:1 matches have ≥95% identity over ≥80% of both proteins; partial matches are v2.1 genes that cover only part of a v3 gene (≥95% identity over ≥80% of the v2.1 protein), e.g. genes merged or extended in v3. Unmatched IDs are not linked.', 'note': 'Leaf, ovule, immature-seed, and mature-seed samples.'},
    }


def _blues(fraction):
    """Sequential colour (light to dark blue) for a 0-1 fraction; returns (background, text colour)."""
    stops = [(247, 251, 255), (222, 235, 247), (198, 219, 239), (158, 202, 225), (107, 174, 214),
             (66, 146, 198), (33, 113, 181), (8, 81, 156), (8, 48, 107)]
    f = 0.0 if fraction != fraction else max(0.0, min(1.0, float(fraction)))
    pos = f * (len(stops) - 1)
    i = min(len(stops) - 2, int(pos))
    frac = pos - i
    rgb = [round(stops[i][c] + (stops[i + 1][c] - stops[i][c]) * frac) for c in range(3)]
    return '#%02x%02x%02x' % tuple(rgb), ('#ffffff' if f > 0.55 else '#1f2937')


def _fmt_value(value):
    if value != value:
        return '-'
    if abs(value) >= 1000:
        return f'{value:,.0f}'
    if abs(value) >= 10:
        return f'{value:.1f}'
    return f'{value:.2f}'


def expression_viewer(request):
    """Expression Atlas-style browser for the deposited GEO expression studies (files are only read)."""
    import json
    import numpy as np
    from . import expression_data as ED

    studies = _expression_studies()
    dataset_key = request.GET.get('dataset', '').strip()
    study = studies.get(dataset_key)
    context = {'studies': studies, 'dataset_key': dataset_key, 'selected_study': study,
               'total_samples': sum(s['samples'] for s in studies.values()),
               'species_count': len({s['species'] for s in studies.values()})}

    # Landing page: per-study summary cards.
    if not study:
        cards = []
        for key, s in studies.items():
            try:
                d = ED.design(key)
                n_linked = len(ED.gene_links(key))
                n_genes = len(ED.read_matrix(s)[0])
            except OSError:
                d, n_linked, n_genes = {'factor_values': {}, 'groups': []}, 0, 0
            cards.append({'key': key, 'study': s, 'factor_values': d['factor_values'],
                          'n_conditions': len(d['groups']), 'n_genes': n_genes, 'n_linked': n_linked})
        context['cards'] = cards
        return render(request, 'genome/expression_viewer.html', context)

    tab = request.GET.get('tab', 'results')
    if tab not in ('results', 'design', 'about', 'downloads'):
        tab = 'results'
    series, _ = ED.read_soft(study)
    d = ED.design(dataset_key)
    links = ED.gene_links(dataset_key)
    ids, columns, values = ED.read_matrix(study)
    mapped_to = ''
    if study.get('assembly_id'):
        asm = GenomeAssembly.objects.select_related('species').filter(pk=study['assembly_id']).first()
        if asm:
            genus, _, epithet = asm.species.name.partition(' ')
            mapped_to = f'{genus[:1]}. {epithet} {asm.assembly_name}'
    context.update({'tab': tab, 'design': d, 'n_genes': len(ids), 'n_linked': len(links), 'mapped_to': mapped_to,
                    'series_summary': ' '.join(series.get('summary', [])),
                    'series_design': ' '.join(series.get('overall_design', []))})

    if tab == 'design':
        groups = []
        for g in d['groups']:
            reps = []
            for i in g['columns']:
                smp = d['samples'][i]
                reps.append({'column': columns[i], 'gsm': smp['gsm'] if smp else '',
                             'title': smp['title'] if smp else '',
                             'characteristics': smp['characteristics'] if smp else {}})
            groups.append({'label': g['label'], 'full': g['full'], 'replicates': reps})
        context['design_groups'] = groups

    if tab == 'about':
        processing = []
        for smp in d['samples']:
            for line in (smp['processing'] if smp else []):
                if line not in processing:
                    processing.append(line)
        context['processing'] = processing

    if tab == 'results':
        view = request.GET.get('view', 'conditions')
        view = view if view in ('conditions', 'samples') else 'conditions'
        colour = request.GET.get('colour', 'relative')
        colour = colour if colour in ('relative', 'absolute') else 'relative'
        sort = request.GET.get('sort', 'variable')
        sort = sort if sort in ('variable', 'highest', 'id') else 'variable'
        query = request.GET.get('q', '').strip()
        try:
            page = max(1, int(request.GET.get('page', '1')))
        except ValueError:
            page = 1
        per_page = 50

        means = ED.group_means(dataset_key)
        disp_means = ED.display_scale(study, means)

        # Which rows: search, or all expressed rows.
        not_found = []
        if query:
            tokens = [t for t in re.split(r'[\s,;]+', query) if t]
            index_by_id = {sid.lower(): i for i, sid in enumerate(ids)}
            by_db = {}
            for sid, info in links.items():
                for k in (info['gene_id'], info['symbol']):
                    if k:
                        by_db.setdefault(k.lower(), []).append(index_by_id[sid.lower()])
            chosen = []
            for tok in tokens:
                low = tok.lower()
                hits = []
                if low in index_by_id:
                    hits = [index_by_id[low]]
                elif low in by_db:
                    hits = by_db[low]
                elif len(low) >= 3:
                    hits = [i for i, sid in enumerate(ids) if low in sid.lower()]
                    if links:
                        hits += [index_by_id[sid.lower()] for sid, info in links.items()
                                 if low in (info['description'] or '').lower()]
                if hits:
                    chosen.extend(hits)
                else:
                    not_found.append(tok)
            rows_idx = list(dict.fromkeys(chosen))
        else:
            rows_idx = list(range(len(ids)))
            if study.get('value_scale') != 'log':
                rows_idx = [i for i in rows_idx if means[i].max() > 0]

        if sort == 'id':
            rows_idx.sort(key=lambda i: ids[i])
        elif sort == 'highest':
            rows_idx.sort(key=lambda i: -disp_means[i].max())
        elif not query:
            spread = disp_means.max(axis=1) - disp_means.min(axis=1)
            rows_idx.sort(key=lambda i: -spread[i])

        total = len(rows_idx)
        pages = max(1, (total + per_page - 1) // per_page)
        page = min(page, pages)
        shown = rows_idx[(page - 1) * per_page: page * per_page]

        if view == 'conditions':
            col_labels = [{'label': g['label'], 'full': g['full'], 'n': len(g['columns'])} for g in d['groups']]
            matrix = means
        else:
            order = [i for g in d['groups'] for i in g['columns']]
            col_labels = [{'label': columns[i], 'full': columns[i], 'n': None, 'group': g['full']}
                          for g in d['groups'] for i in g['columns']]
            matrix = values[:, order]
        disp = ED.display_scale(study, matrix)
        if colour == 'absolute':
            full = ED.display_scale(study, values)
            lo, hi = float(np.nanmin(full)), float(np.nanmax(full))
        rows, profiles = [], {}
        for i in shown:
            if colour == 'relative':
                lo, hi = float(disp[i].min()), float(disp[i].max())
            span = (hi - lo) or 1.0
            cells = []
            for j, (raw, val) in enumerate(zip(matrix[i], disp[i])):
                bg, fg = _blues((val - lo) / span if hi > lo else 0.0)
                cells.append({'bg': bg, 'fg': fg, 'value': _fmt_value(float(raw)), 'label': col_labels[j]['label']})
            info = links.get(ids[i])
            rows.append({'index': i, 'id': ids[i], 'gene': info, 'cells': cells})
            profiles[str(i)] = {
                'id': ids[i], 'gene': info['gene_id'] if info else '',
                'description': (info['description'] if info else '')[:200],
                'tier': (info or {}).get('tier', ''), 'identity': (info or {}).get('identity'),
                'groups': [{'label': g['label'],
                            'values': [round(float(values[i, c]), 4) for c in g['columns']],
                            'samples': [columns[c] for c in g['columns']]} for g in d['groups']],
            }

        legend_lo, legend_hi = ('row minimum', 'row maximum') if colour == 'relative' else (None, None)
        if colour == 'absolute':
            if study.get('value_scale') == 'log':
                legend_lo, legend_hi = _fmt_value(lo), _fmt_value(hi)
            else:
                legend_lo, legend_hi = _fmt_value(10 ** lo - 1), _fmt_value(10 ** hi - 1)
        params = {'dataset': dataset_key, 'tab': 'results', 'view': view, 'colour': colour, 'sort': sort, 'q': query}
        context.update({
            'view': view, 'colour': colour, 'sort': sort, 'query': query, 'not_found': not_found,
            'page': page, 'pages': pages, 'total': total, 'first': (page - 1) * per_page + 1 if total else 0,
            'last': min(page * per_page, total), 'col_labels': col_labels, 'rows': rows,
            'profiles': profiles, 'legend_lo': legend_lo, 'legend_hi': legend_hi,
            'gradient': ', '.join(_blues(x / 8)[0] for x in range(9)),
            'base_query': '&'.join(f'{k}={quote(str(v))}' for k, v in params.items() if v),
        })
    return render(request, 'genome/expression_viewer.html', context)


def expression_download(request, dataset_key, file_type):
    from pathlib import Path
    from django.conf import settings

    study = _expression_studies().get(dataset_key)
    field = {'matrix': 'matrix', 'metadata': 'soft'}.get(file_type)
    if not study or not field:
        raise Http404('Expression dataset file not found.')

    import_root = (Path(settings.BASE_DIR) / 'data' / 'expression_imports').resolve()
    file_path = (import_root / study[field]).resolve()
    if import_root not in file_path.parents or not file_path.is_file():
        raise Http404('Expression dataset file not found.')
    return FileResponse(open(file_path, 'rb'), as_attachment=True, filename=file_path.name)


def expression_heatmap_data(request, dataset_key):
    """Return a compact, row-normalized source-matrix payload for canvas display."""
    import gzip
    from pathlib import Path
    from django.conf import settings

    study = _expression_studies().get(dataset_key)
    if not study:
        raise Http404('Expression dataset not found.')

    import_root = (Path(settings.BASE_DIR) / 'data' / 'expression_imports').resolve()
    matrix_path = (import_root / study['matrix']).resolve()
    if import_root not in matrix_path.parents or not matrix_path.is_file():
        raise Http404('Expression matrix not found.')

    delimiter = '\t' if matrix_path.name.endswith('.tab.gz') or 'Raw_Counts' in matrix_path.name else ','
    feature_ids, ranges, intensity_bytes = [], [], bytearray()
    with gzip.open(matrix_path, 'rt', encoding='utf-8-sig', newline='') as handle:
        reader = csv.reader(handle, delimiter=delimiter)
        header = next(reader)
        sample_labels = header[1:]
        for row in reader:
            if not row:
                continue
            try:
                values = [float(value) for value in row[1:]]
            except ValueError:
                continue
            if len(values) != len(sample_labels):
                continue
            low, high = min(values), max(values)
            spread = high - low
            feature_ids.append(row[0].strip())
            ranges.append([low, high])
            intensity_bytes.extend(round(((value - low) / spread * 255) if spread else 0) for value in values)

    return JsonResponse({
        'feature_ids': feature_ids,
        'sample_labels': sample_labels,
        'ranges': ranges,
        'intensities': base64.b64encode(intensity_bytes).decode('ascii'),
        'scale': 'Each row is scaled from its own minimum to maximum submitted value.',
    })


def variation_browser(request):
    """Browse public PopAmaranth population-diversity tracks by source interval."""
    import csv
    import json
    from pathlib import Path
    from django.conf import settings

    track_root = Path(settings.BASE_DIR) / 'data' / 'variation_imports' / 'popamaranth' / 'tracks'
    populations = ['caudatus', 'cruentus', 'hypochondriacus', 'hybridus', 'quitensis']
    metrics = {
        'pi': 'Nucleotide diversity (pi)',
        'tajima': "Tajima's D",
        'watterson': "Watterson's theta",
        'relativepi': 'Relative nucleotide diversity',
    }
    comparisons = [
        'caudatus_hybridus', 'caudatus_hypochondriacus', 'cruentus_caudatus',
        'cruentus_hybridus', 'cruentus_hypochondriacus', 'cruentus_quitensis',
        'hypochondriacus_hybridus', 'hypochondriacus_quitensis',
        'quitensis_caudatus', 'quitensis_hybridus',
    ]
    active_tab = request.GET.get('tab', 'diversity')
    population = request.GET.get('population', 'hypochondriacus')
    metric = request.GET.get('metric', 'pi')
    comparison = request.GET.get('comparison', 'hypochondriacus_hybridus')
    sequence = request.GET.get('sequence', '').strip()
    start = request.GET.get('start', '').strip()
    end = request.GET.get('end', '').strip()
    rows, sweeps, message = [], [], ''

    if population not in populations:
        population = 'hypochondriacus'
    if metric not in metrics:
        metric = 'pi'
    if comparison not in comparisons:
        comparison = 'hypochondriacus_hybridus'

    try:
        start_value = int(start) if start else 0
        end_value = int(end) if end else None
        if start_value < 0 or (end_value is not None and end_value <= start_value):
            raise ValueError
    except ValueError:
        start_value, end_value = 0, None
        message = 'Enter a valid positive interval where end is greater than start.'

    if sequence and not message:
        if active_tab == 'fst':
            source_file, field_name = track_root / 'FST.txt', comparison
        else:
            source_file, field_name = track_root / 'neutrality_statistics.txt', f'{metric}_{population}'
        try:
            if active_tab != 'sweeps':
                with open(source_file, encoding='utf-8', newline='') as handle:
                    for record in csv.DictReader(handle, delimiter='\t'):
                        if record['CHR'] != sequence:
                            continue
                        window_start, window_end = int(record['START']), int(record['END'])
                        if window_end < start_value or (end_value is not None and window_start > end_value):
                            continue
                        value = record.get(field_name, '')
                        if not value:
                            continue
                        rows.append({'start': window_start, 'end': window_end, 'value': float(value)})
                        if len(rows) >= 500:
                            break
            if active_tab == 'sweeps':
                sweep_file = track_root / f'sweep_{population}.BedGraph'
                if sweep_file.is_file():
                    with open(sweep_file, encoding='utf-8') as handle:
                        for line in handle:
                            fields = line.rstrip('\n').split('\t')
                            if len(fields) < 4 or fields[0] != sequence:
                                continue
                            window_start, window_end = int(fields[1]), int(fields[2])
                            if window_end >= start_value and (end_value is None or window_start <= end_value):
                                sweeps.append({'start': window_start, 'end': window_end, 'score': fields[3]})
        except FileNotFoundError:
            message = 'The PopAmaranth source track is not installed on this server.'
        if not rows and not sweeps and not message:
            message = 'No source-track records matched this reference sequence and interval.'

    value_label = 'FST' if active_tab == 'fst' else metrics[metric]
    context = {
        'populations': populations,
        'metrics': metrics,
        'comparisons': comparisons,
        'active_tab': active_tab,
        'population': population,
        'metric': metric,
        'comparison': comparison,
        'sequence': sequence,
        'start': start,
        'end': end,
        'rows': rows,
        'sweeps': sweeps,
        'message': message,
        'value_label': value_label,
        'chart_labels_json': json.dumps([f"{row['start']}-{row['end']}" for row in rows]),
        'chart_values_json': json.dumps([row['value'] for row in rows]),
    }
    return render(request, 'genome/variation_browser.html', context)


def popamaranth_browser(request):
    """Embed the Population Genome Browser using the JBrowse 2 web client."""
    return render(request, 'genome/popamaranth_browser.html')


def popamaranth_jbrowse2_config(request):
    """Expose legacy PopAmaranth indexed tracks through a JBrowse 2 config."""
    data_root = Path(settings.BASE_DIR) / 'static' / 'popamaranth' / 'data'
    config = build_jbrowse_config(
        GenomeAssembly.objects.select_related('species').order_by('species__name', 'assembly_name')
    )
    reference_dir = data_root / 'jbrowse2_reference'
    reference_fasta = reference_dir / 'Ahypochondriacus_v2_population_reference.fa.gz'
    reference_fai = reference_dir / 'Ahypochondriacus_v2_population_reference.fa.gz.fai'
    reference_gzi = reference_dir / 'Ahypochondriacus_v2_population_reference.fa.gz.gzi'
    if not all(path.is_file() for path in (reference_fasta, reference_fai, reference_gzi)):
        # Do not attach population tracks to a mismatched modern assembly.
        # The exact legacy reference is generated in the background first.
        return JsonResponse(config)

    # The population VCFs and quantitative tracks use this published v2.0
    # scaffold dictionary. It is intentionally separate from newer assemblies.
    assembly_name = 'Ahypochondriacus_v2_population_reference'
    data_url = '/genome/variation/popamaranth/data'
    tracks = []

    annotation_file = 'Ahypochondriacus_459_v2.1.gene.gff3.gz'
    annotation_index = f'{annotation_file}.tbi'
    if (data_root / annotation_file).is_file() and (data_root / annotation_index).is_file():
        tracks.append({
            'type': 'FeatureTrack',
            'trackId': 'population-gene-annotation',
            'name': 'Gene annotation - A. hypochondriacus v2.1',
            'assemblyNames': [assembly_name],
            'category': ['Annotation'],
            'adapter': {
                'type': 'Gff3TabixAdapter',
                'gffGzLocation': {'uri': f'{data_url}/{annotation_file}', 'locationType': 'UriLocation'},
                'index': {'location': {'uri': f'{data_url}/{annotation_index}', 'locationType': 'UriLocation'}},
            },
            'displays': [{'type': 'LinearBasicDisplay', 'displayId': 'population-gene-annotation-display'}],
        })

    for vcf_path in sorted(data_root.glob('*.vcf.gz')):
        index_path = data_root / f'{vcf_path.name}.tbi'
        if not index_path.is_file():
            continue
        label = vcf_path.name.removesuffix('.vcf.gz').replace('_', ' ')
        tracks.append({
            'type': 'VariantTrack',
            'trackId': f'population-vcf-{vcf_path.stem}',
            'name': f'Variants - A. {label}',
            'assemblyNames': [assembly_name],
            'category': ['Population variants'],
            'adapter': {
                'type': 'VcfTabixAdapter',
                'vcfGzLocation': {'uri': f'{data_url}/{vcf_path.name}', 'locationType': 'UriLocation'},
                'index': {'location': {'uri': f'{data_url}/{index_path.name}', 'locationType': 'UriLocation'}},
            },
            'displays': [{'type': 'LinearVariantDisplay', 'displayId': f'population-vcf-{vcf_path.stem}-display'}],
        })

    for bw_path in sorted(data_root.glob('*.bw')):
        label = bw_path.stem.replace('_', ' ')
        tracks.append({
            'type': 'QuantitativeTrack',
            'trackId': f'population-quant-{bw_path.stem}',
            'name': label,
            'assemblyNames': [assembly_name],
            'category': ['Population statistics'],
            'adapter': {
                'type': 'BigWigAdapter',
                'bigWigLocation': {'uri': f'{data_url}/{bw_path.name}', 'locationType': 'UriLocation'},
            },
            'displays': [{'type': 'LinearWiggleDisplay', 'displayId': f'population-quant-{bw_path.stem}-display'}],
        })

    config['assemblies'].append(
        {
            'name': assembly_name,
            'displayName': 'A. hypochondriacus v2.0 population reference',
            'sequence': {
                'type': 'ReferenceSequenceTrack',
                'trackId': 'population-reference-sequences',
                'adapter': {
                    'type': 'IndexedFastaAdapter',
                    'fastaLocation': {'uri': f'{data_url}/jbrowse2_reference/{reference_fasta.name}', 'locationType': 'UriLocation'},
                    'faiLocation': {'uri': f'{data_url}/jbrowse2_reference/{reference_fai.name}', 'locationType': 'UriLocation'},
                    'gziLocation': {'uri': f'{data_url}/jbrowse2_reference/{reference_gzi.name}', 'locationType': 'UriLocation'},
                },
            },
        }
    )
    config['tracks'].extend(tracks)
    config['defaultSession'] = {
        'name': 'Population genome browser',
        'drawerWidth': 360,
        'views': [{
            'id': 'population-linear-view',
            'type': 'LinearGenomeView',
            'offsetPx': 0,
            'bpPerPx': 1500,
            'displayedRegions': [{
                'refName': 'Scaffold_1',
                'start': 0,
                'end': 1000000,
                'assemblyName': assembly_name,
            }],
            # The selector stays available with all reference assemblies and
            # tracks registered. Loading every BigWig at once is avoided.
            'trackSelectorType': 'hierarchical',
            'tracks': [],
        }],
    }
    return JsonResponse(config)


@xframe_options_sameorigin
def popamaranth_jbrowse(request):
    """Serve a JBrowse entry point configured for the local range-aware data endpoint."""
    return render(request, 'genome/popamaranth_jbrowse.html')


def popamaranth_jbrowse_config(request):
    """Provide the configuration JBrowse expects beside its browser entry point."""
    config = """[aboutThisBrowser]
title = AmaranthusDB Population Genome Browser
description = Population diversity and variant tracks for grain amaranths and wild relatives

[trackSelector]
sortHierarchical = true
collapsedCategories = Differentiation,Diversity,Selection,Variant Call
categoryOrder = Annotation,Differentiation,Diversity,Selection,Variant Call,Species,Name

[trackMetadata]
sources = /genome/variation/popamaranth/data/Tracks_metadata.csv

[GENERAL]
classicMenu = true
defaultTracks = Gene annotation A. hypochondriacus v2.1
forceTracks = Gene annotation A. hypochondriacus v2.1
hideGenomeOptions = true
refSeqOrder = length descending
dataRoot = /genome/variation/popamaranth/data/
include = {dataRoot}/trackList.json

[plugins.NeatCanvasFeatures]
location = /static/popamaranth/plugins/NeatCanvasFeatures
[plugins.CategoryUrl]
location = /static/popamaranth/plugins/CategoryUrl
[plugins.RegexSequenceSearch]
location = /static/popamaranth/plugins/RegexSequenceSearch
[plugins.ThemeComponent-RightAlignedControls]
location = /static/popamaranth/plugins/ThemeComponent-RightAlignedControls
[plugins.RemoveGridOption]
location = /static/popamaranth/plugins/RemoveGridOption
[plugins.ThemeComponent-Colors-BlackWhite-BlueGreen]
location = /static/popamaranth/plugins/ThemeComponent-Colors-BlackWhite-BlueGreen
[plugins.HierarchicalCheckboxPlugin]
location = /static/popamaranth/plugins/HierarchicalCheckboxPlugin
[plugins.PiechartPlugin]
location = /static/popamaranth/plugins/PiechartPlugin
[plugins.MultiBigWig]
location = /static/popamaranth/plugins/MultiBigWig
[plugins.fullscreen-jbrowse]
location = /static/popamaranth/plugins/fullscreen-jbrowse
"""
    return HttpResponse(config, content_type='text/plain; charset=utf-8')


def _popamaranth_file_chunks(path, start, length, chunk_size=1024 * 1024):
    with open(path, 'rb') as handle:
        handle.seek(start)
        remaining = length
        while remaining:
            block = handle.read(min(chunk_size, remaining))
            if not block:
                break
            remaining -= len(block)
            yield block


def popamaranth_data(request, relative_path):
    """Serve JBrowse data with HTTP byte-range support for indexed binary tracks."""
    data_root = (Path(settings.BASE_DIR) / 'static' / 'popamaranth' / 'data').resolve()
    file_path = (data_root / relative_path).resolve()
    if data_root not in file_path.parents or not file_path.is_file():
        raise Http404('Population browser data file was not found.')

    file_size = file_path.stat().st_size
    content_type, _ = guess_type(str(file_path))
    content_type = 'application/gzip' if file_path.suffix == '.gz' else (content_type or 'application/octet-stream')
    range_header = request.headers.get('Range', '')
    response_headers = {'Accept-Ranges': 'bytes'}

    if range_header:
        match = re.fullmatch(r'bytes=(\d*)-(\d*)', range_header.strip())
        if not match:
            return HttpResponse(status=416, headers={'Content-Range': f'bytes */{file_size}'})
        start_text, end_text = match.groups()
        if not start_text and not end_text:
            return HttpResponse(status=416, headers={'Content-Range': f'bytes */{file_size}'})
        if start_text:
            start = int(start_text)
            end = min(int(end_text), file_size - 1) if end_text else file_size - 1
        else:
            length = min(int(end_text), file_size)
            start, end = file_size - length, file_size - 1
        if start >= file_size or start > end:
            return HttpResponse(status=416, headers={'Content-Range': f'bytes */{file_size}'})
        length = end - start + 1
        response_headers.update({
            'Content-Range': f'bytes {start}-{end}/{file_size}',
            'Content-Length': str(length),
        })
        return StreamingHttpResponse(
            _popamaranth_file_chunks(file_path, start, length),
            status=206,
            content_type=content_type,
            headers=response_headers,
        )

    response_headers['Content-Length'] = str(file_size)
    return FileResponse(open(file_path, 'rb'), content_type=content_type, headers=response_headers)


PAN_CATEGORIES = [
    ('core', 'Core', 'in every genome'),
    ('softcore', 'Soft-core', 'in all but one genome'),
    ('shell', 'Shell', 'in some genomes (2 to all but two)'),
    ('private', 'Private', 'in a single genome'),
]


def _pan_category(n, total):
    if n >= total:
        return 'core'
    if n == total - 1 and total > 2:
        return 'softcore'
    if n == 1:
        return 'private'
    return 'shell'


def _pan_filter(view, cat, total):
    field = 'n_species' if view == 'species' else 'n_assemblies'
    if cat == 'core':
        return {field: total}
    if cat == 'softcore':
        return {field: total - 1}
    if cat == 'private':
        return {field: 1}
    return {field + '__gte': 2, field + '__lte': total - 2}


@lru_cache(maxsize=2)
def _pangenome_stats(_stamp):
    """Pangenome summary from the stored OrthoFinder orthogroups (species and assembly views)."""
    from .models import Orthogroup
    ogs = list(Orthogroup.objects.values_list('og_id', 'n_assemblies', 'n_species', 'gene_counts', 'assigned'))
    asm_ids = sorted({int(a) for _, _, _, gc, _ in ogs for a in gc})
    asms = {a.pk: a for a in GenomeAssembly.objects.select_related('species').filter(pk__in=asm_ids)}
    asm_species = {pk: a.species_id for pk, a in asms.items()}
    species = {s.pk: s for s in Species.objects.filter(pk__in=set(asm_species.values()))}
    views = {}
    for view in ('species', 'assembly'):
        if view == 'species':
            genomes = sorted(species, key=lambda k: species[k].name)
            label = {k: species[k].name for k in genomes}
            key_of = lambda a: asm_species[a]
        else:
            genomes = sorted(asms, key=lambda k: asms[k].full_display_name.lower())
            label = {k: asms[k].full_display_name for k in genomes}
            key_of = lambda a: a
        total = len(genomes)
        cats = {c: {'families': 0, 'genes': 0, 'unassigned': 0} for c, _, _ in PAN_CATEGORIES}
        hist = [0] * (total + 1)
        per = {g: {c: 0 for c, _, _ in PAN_CATEGORIES} for g in genomes}
        fam = {g: 0 for g in genomes}
        for og, n_asm, n_sp, gc, assigned in ogs:
            n = n_sp if view == 'species' else n_asm
            cat = _pan_category(n, total)
            hist[n] += 1
            cats[cat]['families'] += 1
            genes_here = {}
            for a, cnt in gc.items():
                k = key_of(int(a))
                genes_here[k] = genes_here.get(k, 0) + cnt
            n_genes = sum(genes_here.values())
            cats[cat]['genes'] += n_genes
            if not assigned:
                cats[cat]['unassigned'] += n_genes
            for k, cnt in genes_here.items():
                per[k][cat] += cnt
                fam[k] += 1
        rows = []
        for g in genomes:
            tot = sum(per[g].values())
            rows.append({'key': g, 'label': label[g], 'total': tot, 'families': fam[g],
                         'cats': [{'key': c, 'genes': per[g][c], 'pct': 100.0 * per[g][c] / tot if tot else 0}
                                  for c, _, _ in PAN_CATEGORIES],
                         'species': species[g].name if view == 'species' else asms[g].species.name,
                         'asm_pk': None if view == 'species' else g})
        all_genes = sum(c['genes'] for c in cats.values())
        # Pan/core accumulation: families in the union / intersection of k randomly chosen genomes.
        import numpy as np
        import itertools
        import random
        col = {g: i for i, g in enumerate(genomes)}
        pres = np.zeros((len(ogs), total), dtype=bool)
        for r, (og, n_asm, n_sp, gc, assigned) in enumerate(ogs):
            for a in gc:
                pres[r, col[key_of(int(a))]] = True
        rng = random.Random(42)
        curve = []
        for k in range(1, total + 1):
            combos = list(itertools.combinations(range(total), k)) if len(list(itertools.islice(itertools.combinations(range(total), k), 301))) <= 300 \
                else [tuple(sorted(rng.sample(range(total), k))) for _ in range(300)]
            pan = [int(pres[:, list(c)].any(axis=1).sum()) for c in combos]
            core = [int(pres[:, list(c)].all(axis=1).sum()) for c in combos]
            curve.append({'k': k, 'pan': [min(pan), float(np.median(pan)), max(pan)],
                          'core': [min(core), float(np.median(core)), max(core)], 'n': len(combos)})
        views[view] = {
            'curve': curve,
            'total': total, 'rows': rows,
            'cats': [{'key': c, 'name': n, 'desc': d.replace('genomes', 'species' if view == 'species' else 'assemblies')
                      .replace('genome', 'species' if view == 'species' else 'assembly'), **cats[c],
                      'pct_genes': 100.0 * cats[c]['genes'] / all_genes if all_genes else 0} for c, n, d in PAN_CATEGORIES],
            'hist': [{'n': i, 'families': hist[i], 'cat': _pan_category(i, total)} for i in range(1, total + 1)],
            'families': len(ogs), 'genes': all_genes,
        }
    method = ogs and __import__('genome.models', fromlist=['Orthogroup']).Orthogroup.objects.values_list('method', flat=True).first()
    return {'views': views, 'method': method or '', 'n_species': len(species), 'n_assemblies': len(asms),
            'assemblies': [asms[k] for k in sorted(asms, key=lambda k: asms[k].full_display_name.lower())],
            'assembly_labels': [asms[k].full_display_name for k in sorted(asms, key=lambda k: asms[k].full_display_name.lower())]}


def _family_viz(og, genes, asms, query_gene=''):
    """Data for the gene-family views: gene tree, copy number on the species tree, gene structures."""
    from . import orthofinder_data as OF
    member_ids = [g.gene_id for g in genes]
    tree = OF.gene_tree(og.og_id, member_ids)
    order = [tree['leaf_map'][x] for x in OF.leaf_order(tree['newick'])] if tree else []
    pos = {gid: i for i, gid in enumerate(order)}
    ordered = sorted(genes, key=lambda g: (pos.get(g.gene_id, 10**9), g.assembly.species.name, g.gene_id))
    asm_label = {a.pk: a.full_display_name for a in asms}
    members = {g.gene_id: {'asm': g.assembly_id, 'asm_label': asm_label.get(g.assembly_id, ''),
                           'species': g.assembly.species.name, 'desc': (g.description or '')[:120]} for g in genes}
    # Gene structures: primary (else first) transcript of each member, in tree order; capped for very large families.
    cap = 60
    shown = ordered[:cap]
    structures = []
    tx_by_gene = {}
    for tx in Transcript.objects.filter(gene__in=shown).order_by('-is_primary', 'transcript_id').prefetch_related('exons', 'cds_regions'):
        tx_by_gene.setdefault(tx.gene_id, tx)
    for g in shown:
        tx = tx_by_gene.get(g.gene_id)
        exons = sorted([e.start, e.end] for e in (tx.exons.all() if tx else g.direct_exons.all()))
        cds = sorted([c.start, c.end] for c in tx.cds_regions.all()) if tx else []
        structures.append({'id': g.gene_id, 'start': g.start, 'end': g.end, 'strand': g.strand, 'exons': exons, 'cds': cds})
    return {'tree': tree, 'members': members, 'species_tree': OF.species_tree(),
            'counts': {str(k): v for k, v in og.gene_counts.items()},
            'asm_labels': {str(a.pk): a.full_display_name for a in asms},
            'asm_species': {str(a.pk): a.species.name for a in asms},
            'structures': structures, 'n_members': len(genes), 'cap': cap, 'query': query_gene}


def pangenome_browser(request):
    from django.core.paginator import Paginator
    from .models import Orthogroup
    stamp = Orthogroup.objects.count()
    stats = _pangenome_stats(stamp)
    view = request.GET.get('view', 'species')
    if view not in ('species', 'assembly'):
        view = 'species'
    v = stats['views'][view]
    cat = request.GET.get('cat', '')
    q = request.GET.get('q', '').strip()
    context = {'stats': stats, 'view': view, 'v': v, 'cat': cat, 'q': q, 'categories': PAN_CATEGORIES}

    # Gene-family list: by category, or found by orthogroup / gene ID.
    qs = Orthogroup.objects.all()
    if q:
        gene = Gene.objects.filter(gene_id__iexact=q).values_list('orthogroup_id', flat=True).first()
        qs = qs.filter(og_id__iexact=gene or q)
    if cat in dict((c, n) for c, n, _ in PAN_CATEGORIES):
        qs = qs.filter(**_pan_filter(view, cat, v['total']))
    qs = qs.order_by('-n_genes', 'og_id')
    page = Paginator(qs, 25).get_page(request.GET.get('page'))
    asms = stats['assemblies']
    fams = []
    for og in page:
        n = og.n_species if view == 'species' else og.n_assemblies
        counts = [og.gene_counts.get(str(a.pk), 0) for a in asms]
        fams.append({'og': og, 'cat': _pan_category(n, v['total']), 'counts': counts})
    context.update({'page_obj': page, 'families': fams, 'asm_list': asms})

    # Old links (?og=OG...) now open the family's own page.
    og_id = request.GET.get('og', '').strip()
    if og_id:
        url = reverse('genome:pangenome_family', args=[og_id])
        return redirect(url + (f'?gene={quote(q)}' if q else ''))
    return render(request, 'genome/pangenome_browser.html', context)


def pangenome_family(request, og_id):
    """One gene family on its own page: gene tree, copy number, gene structures and members."""
    from .models import Orthogroup
    og = get_object_or_404(Orthogroup, og_id=og_id)
    stats = _pangenome_stats(Orthogroup.objects.count())
    asms = stats['assemblies']
    gene_q = request.GET.get('gene', '').strip()
    genes = list(Gene.objects.filter(orthogroup=og).select_related('assembly__species').order_by('assembly__species__name', 'gene_id'))
    by_asm = {}
    for g in genes:
        by_asm.setdefault(g.assembly_id, []).append(g)
    in_family = gene_q and any(g.gene_id.lower() == gene_q.lower() for g in genes)
    context = {
        'stats': stats,
        'family': {
            'og': og, 'cat_species': _pan_category(og.n_species, stats['views']['species']['total']),
            'cat_assembly': _pan_category(og.n_assemblies, stats['views']['assembly']['total']),
            'groups': [{'asm': a, 'genes': by_asm.get(a.pk, [])} for a in asms],
            'query_gene': gene_q if in_family else ''},
        'family_viz': _family_viz(og, genes, asms, gene_q if in_family else ''),
        'back_url': reverse('genome:pangenome_browser') + (f'?q={quote(gene_q)}#families' if gene_q else '#families'),
    }
    return render(request, 'genome/pangenome_family.html', context)


def coexpression(request):
    """Co-expression computed from the Expression Atlas study values (studies with enough samples only)."""
    from . import expression_data as ED
    studies = ED.coexpression_studies()
    query = request.GET.get('q', '').strip()
    dataset = request.GET.get('dataset', '')
    if dataset not in studies:
        dataset = 'GSE326567' if 'GSE326567' in studies else next(iter(studies), '')
    try:
        top = max(5, min(100, int(request.GET.get('top', 25))))
    except ValueError:
        top = 25
    context = {'query': query, 'dataset': dataset, 'top': top, 'top_choices': [10, 25, 50, 100],
               'studies': studies, 'study': studies.get(dataset), 'min_samples': ED.COEXPR_MIN_SAMPLES}
    if not (query and dataset):
        return render(request, 'genome/coexpression.html', context)

    study = studies[dataset]
    ids, columns, values = ED.read_matrix(study)
    links = ED.gene_links(dataset)
    # Accept the study's own ID or a database gene ID it is linked to.
    low = query.lower()
    rows = [i for i, sid in enumerate(ids) if sid.lower() == low]
    if not rows:
        rows = [i for i, sid in enumerate(ids) if (links.get(sid) or {}).get('gene_id', '').lower() == low]
        rows.sort(key=lambda i: links[ids[i]].get('tier') == 'partial')   # prefer a 1:1 match
    if not rows:
        context['not_found'] = True
        return render(request, 'genome/coexpression.html', context)
    row = rows[0]
    res = ED.coexpressed(dataset, row, top)
    context.update({'query_row': {'id': ids[row], 'gene': links.get(ids[row])},
                    'other_rows': [ids[i] for i in rows[1:]]})
    if res is None:
        context['not_expressed'] = True
        return render(request, 'genome/coexpression.html', context)

    # Heatmap: query gene + hits, condition means of the log values, each row scaled to its own min/max.
    keep, z, logv = ED._coexpr_matrix(dataset)
    groups = ED.design(dataset)['groups']
    heat_rows = [(row, None, None)] + res['hits']
    heat = []
    for i, r, pval in heat_rows:
        means = [float(logv[i, g['columns']].mean()) for g in groups]
        lo, hi = min(means), max(means)
        cells = []
        for g, m in zip(groups, means):
            bg, fg = _blues((m - lo) / (hi - lo) if hi > lo else 0.0)
            cells.append({'bg': bg, 'fg': fg, 'label': g['full'], 'value': round(m, 2)})
        info = links.get(ids[i])
        heat.append({'id': ids[i], 'gene': info, 'r': r, 'p': pval, 'cells': cells, 'is_query': r is None})
    context.update({'result': res, 'heat': heat, 'groups': groups,
                    'transform': 'counts per million, then log2(x + 1)' if ED._is_raw_counts(study) else 'log2(x + 1)'})
    return render(request, 'genome/coexpression.html', context)


def qtl_viewer(request):
    from django.shortcuts import redirect
    return redirect('genome:qtl_gwas')


def linkage_maps(request):
    """Render reported AmaranthQTLdb linkage-group summaries on a cM scale."""
    import json
    from pathlib import Path

    root = Path(settings.BASE_DIR) / 'data' / 'qtl_imports' / 'amaranthqtldb'
    try:
        with (root / 'linkage_maps.csv').open(encoding='utf-8', newline='') as handle:
            maps = list(csv.DictReader(handle))
        with (root / 'linkage_groups.csv').open(encoding='utf-8', newline='') as handle:
            groups = list(csv.DictReader(handle))
    except FileNotFoundError:
        maps, groups = [], []
    # Only maps with published per-group data can be drawn; the others are listed in a note.
    has_groups = {g['map_id'] for g in groups}
    for m in maps:
        study = re.sub(r'^([A-Za-z]+)(\d{4})$', r'\1 \2', m.get('study_id', ''))
        m['label'] = f"{m['species']}, {study} ({m['population']})"
    drawable = [m for m in maps if m['map_id'] in has_groups]
    missing = [m for m in maps if m['map_id'] not in has_groups]
    selected = request.GET.get('map') or (drawable[0]['map_id'] if drawable else '')
    if selected not in has_groups and drawable:
        selected = drawable[0]['map_id']
    selected_map = next((item for item in maps if item['map_id'] == selected), None)
    selected_groups = [item for item in groups if item['map_id'] == selected]
    selected_groups.sort(key=lambda item: int(item['linkage_group']) if item['linkage_group'].isdigit() else item['linkage_group'])
    return render(request, 'genome/linkage_maps.html', {
        'maps': drawable,
        'missing_maps': missing,
        'selected': selected,
        'selected_map': selected_map,
        'groups_json': json.dumps(selected_groups),
    })


def _qtl_species_filter(qs, species_id):
    """QTL records of a species: linked through an assembly, or (as in AmaranthQTLdb) named in species_label."""
    from django.db.models import Q as _Q
    sp = Species.objects.filter(pk=species_id).first() if str(species_id).isdigit() else None
    if sp is None:
        return qs.none()
    return qs.filter(_Q(assembly__species_id=sp.pk) | _Q(species_label=sp.name))


def qtl_gwas(request):
    import json as _json
    from django.db.models import Q as _Q
    try:
        from .models import QTL
        query         = request.GET.get('q', '').strip()
        species_id    = request.GET.get('species', '')
        trait_cat     = request.GET.get('trait', '')
        assembly_id   = request.GET.get('assembly', '')
        record_type   = request.GET.get('type', '')

        qs = QTL.objects.select_related('assembly__species', 'chromosome')
        if query:
            qs = qs.filter(_Q(name__icontains=query) | _Q(trait__icontains=query) | _Q(candidate_genes__icontains=query))
        if species_id:
            qs = _qtl_species_filter(qs, species_id)
        if trait_cat:
            qs = qs.filter(trait_category=trait_cat)
        if assembly_id:
            qs = qs.filter(assembly_id=assembly_id)
        if record_type:
            qs = qs.filter(record_type=record_type)

        paginator = Paginator(qs, 15)
        page = request.GET.get('page', 1)
        try:
            page_obj = paginator.page(page)
        except (PageNotAnInteger, EmptyPage):
            page_obj = paginator.page(1)

        trait_counts = {}
        base_qs = _qtl_species_filter(QTL.objects.all(), species_id) if species_id else QTL.objects.all()
        for tc in base_qs.values('trait_category').annotate(n=Count('id')):
            trait_counts[tc['trait_category']] = tc['n']

        # Karyogram data: top assembly by QTL count
        karyogram_assembly = None
        karyogram_json = '[]'
        if assembly_id:
            karyogram_assembly = GenomeAssembly.objects.filter(pk=assembly_id).first()
        elif species_id:
            karyogram_assembly = GenomeAssembly.objects.filter(species_id=species_id).first()
        else:
            from django.db.models import Count as _Cnt
            top = QTL.objects.values('assembly_id').annotate(n=_Cnt('id')).order_by('-n').first()
            if top and top['assembly_id']:
                karyogram_assembly = GenomeAssembly.objects.filter(pk=top['assembly_id']).first()

        chrom_qtl_map = {}
        if karyogram_assembly:
            chrs = list(Chromosome.objects.filter(assembly=karyogram_assembly).exclude(length__lt=500000).order_by('-length')[:20])
            acc_to_label = {c.name: f'Chr{i+1}' for i, c in enumerate(chrs)}
            kar_list = [{'name': acc_to_label[c.name], 'length': c.length} for c in chrs if c.length]
            karyogram_json = _json.dumps(kar_list)
            for q in QTL.objects.filter(assembly=karyogram_assembly).select_related('chromosome'):
                if q.chromosome and q.chromosome.name in acc_to_label:
                    lbl = acc_to_label[q.chromosome.name]
                    if lbl not in chrom_qtl_map:
                        chrom_qtl_map[lbl] = []
                    chrom_qtl_map[lbl].append({
                        'name': q.name, 'start': q.start or 0, 'stop': q.end or 0,
                        'cat': q.trait_category,
                    })

        if not chrom_qtl_map:
            karyogram_json = '[]'   # no QTL placed on this assembly: don't draw empty chromosomes
        trait_choices = QTL.TRAIT_CATEGORY_CHOICES
        record_type_choices = QTL.RECORD_TYPE_CHOICES
        category_counts = [(key, label, trait_counts.get(key, 0)) for key, label in trait_choices]
        source_count = QTL.objects.exclude(source_database='').values('source_database').distinct().count()
    except Exception:
        page_obj = Paginator([], 50).page(1)
        trait_counts = {}
        karyogram_json = '[]'
        chrom_qtl_map = {}
        trait_choices = []
        record_type_choices = []
        category_counts = []
        source_count = 0
        query = request.GET.get('q', '')
        species_id = request.GET.get('species', '')
        trait_cat = request.GET.get('trait', '')
        assembly_id = request.GET.get('assembly', '')
        record_type = request.GET.get('type', '')

    query_dict = request.GET.copy()
    if 'page' in query_dict:
        del query_dict['page']

    # Published AmaranthQTLdb figures exist for these species only; they follow the species filter.
    figure_files = {
        'hypochondriacus': ('A_hypochondriacus_karyotype.png', 'A_hypochondriacus_circos.png', None),
        'tricolor':        ('A_tricolor_karyotype.png', 'A_tricolor_circos.png', None),
        'tuberculatus':    ('A_tuberculatus_karyotype.png', 'A_tuberculatus_circos.png', 'linkage_map_A_tuberculatus_QTL.png'),
        'palmeri':         ('A_palmeri_karyotype.png', 'A_palmeri_circos.png', None),
    }
    sp_by_epithet = {s.name.split()[-1]: s for s in Species.objects.all()}
    figure_species = [{'key': k, 'label': f'A. {k}', 'pk': sp_by_epithet[k].pk}
                      for k in figure_files if k in sp_by_epithet]
    selected_sp = next((s for s in sp_by_epithet.values() if str(s.pk) == str(species_id)), None)
    if selected_sp is None:
        fig_key = 'hypochondriacus'                       # all species: show the A. hypochondriacus maps
    else:
        fig_key = selected_sp.name.split()[-1] if selected_sp.name.split()[-1] in figure_files else ''
    figures = None
    if fig_key:
        k, c, lm = figure_files[fig_key]
        figures = {'key': fig_key, 'label': f'A. {fig_key}', 'karyotype': 'qtl_figures/' + k,
                   'circos': 'qtl_figures/' + c, 'linkage': ('qtl_figures/' + lm) if lm else ''}
    fig_dict = request.GET.copy()
    for k_ in ('species', 'page'):
        fig_dict.pop(k_, None)

    context = {
        'figures':         figures,
        'figure_species':  figure_species,
        'selected_species_name': selected_sp.name if selected_sp else '',
        'figure_query':    fig_dict.urlencode(),
        'page_obj':        page_obj,
        'query':           query,
        'species_id':      species_id,
        'trait_cat':       trait_cat,
        'assembly_id':     assembly_id,
        'record_type':     record_type,
        'record_type_choices': record_type_choices,
        'trait_counts':    trait_counts,
        'trait_choices':   trait_choices,
        'category_counts': category_counts,
        'source_count':    source_count,
        'karyogram_json':  karyogram_json,
        'chrom_qtl_json':  _json.dumps(chrom_qtl_map),
        # Only species that have QTL records; assembly filter only when QTLs are placed on assemblies.
        'species_all':     Species.objects.filter(_Q(name__in=QTL.objects.values('species_label')) |
                                                  _Q(pk__in=QTL.objects.values('assembly__species_id'))).order_by('name'),
        'query_string':    query_dict.urlencode(),
    }
    return render(request, 'genome/qtl_gwas.html', context)


def qtl_export(request, format):
    """Download the currently selected QTL records as CSV or BED."""
    from .models import QTL
    from django.db.models import Q as _Q

    if format not in ('csv', 'bed'):
        raise Http404('Unsupported QTL export format.')
    qs = QTL.objects.select_related('assembly__species', 'chromosome')
    query = request.GET.get('q', '').strip()
    if query:
        qs = qs.filter(_Q(name__icontains=query) | _Q(trait__icontains=query) | _Q(candidate_genes__icontains=query))
    if request.GET.get('species'):
        qs = _qtl_species_filter(qs, request.GET['species'])
    if request.GET.get('trait'):
        qs = qs.filter(trait_category=request.GET['trait'])
    if request.GET.get('assembly'):
        qs = qs.filter(assembly_id=request.GET['assembly'])
    if request.GET.get('type'):
        qs = qs.filter(record_type=request.GET['type'])

    response = HttpResponse(content_type='text/csv' if format == 'csv' else 'text/plain')
    response['Content-Disposition'] = f'attachment; filename="amaranthdb_qtls.{format}"'
    writer = csv.writer(response, delimiter='\t' if format == 'bed' else ',')
    if format == 'bed':
        # Published coordinates: chromosome as reported, interval (or peak), reference genome as an extra column.
        writer.writerow(['#chrom', 'start', 'end', 'name', 'score', 'strand', 'trait', 'reference_genome', 'source_id'])
        for qtl in qs:
            chrom = qtl.chromosome.name if qtl.chromosome else qtl.chromosome_label
            start, end = (qtl.start, qtl.end) if qtl.start and qtl.end else ((qtl.peak_bp, qtl.peak_bp) if qtl.peak_bp else (None, None))
            if not chrom or start is None:
                continue
            writer.writerow([chrom, max(0, start - 1), end, qtl.name, qtl.lod_score if qtl.lod_score is not None else 0,
                             '.', qtl.trait, qtl.reference_genome, qtl.source_record_id])
    else:
        writer.writerow(['AmaranthQTLdb ID', 'Locus name', 'Record type', 'Trait', 'Trait (as published)', 'Category', 'Species',
                         'Chromosome', 'Reference genome', 'Start (bp)', 'End (bp)', 'Peak (bp)', 'Position (cM)', 'LOD',
                         'p-value', 'PVE (%)', 'Additive effect', 'Dominance effect', 'Marker', 'Candidate genes',
                         'Population', 'Environment', 'Method', 'Study', 'Source in paper', 'Notes', 'Source'])
        blank = lambda v: '' if v is None else v
        for qtl in qs:
            writer.writerow([qtl.source_record_id, qtl.name, qtl.get_record_type_display(), qtl.trait, qtl.trait_original,
                             qtl.get_trait_category_display(),
                             qtl.assembly.species.name if qtl.assembly else qtl.species_label,
                             qtl.chromosome.name if qtl.chromosome else qtl.chromosome_label, qtl.reference_genome,
                             blank(qtl.start), blank(qtl.end), blank(qtl.peak_bp), qtl.position_cm, blank(qtl.lod_score),
                             blank(qtl.p_value), blank(qtl.r2_pve), qtl.additive_effect, qtl.dominance_effect, qtl.peak_marker,
                             qtl.candidate_genes, qtl.population, qtl.environment, qtl.method, qtl.study_id,
                             qtl.references, qtl.notes, qtl.source_database])
    return response


def qtl_detail(request, pk):
    import json as _json
    from .models import QTL
    record = get_object_or_404(QTL, pk=pk)
    from .models import QTLStudy
    study = QTLStudy.objects.filter(study_id=record.study_id).first() if record.study_id else None

    candidate_genes_list = []
    for text in [g.strip() for g in (record.candidate_genes or '').split(';') if g.strip()]:
        first = text.split()[0].strip('(),')
        gene = Gene.objects.filter(Q(gene_id=first) | Q(locus_tag=first)).values_list('gene_id', flat=True).first()
        candidate_genes_list.append({'text': text, 'gene_id': gene})
    references_list = [r.strip() for r in (record.references or '').split(';') if r.strip()]
    interval_size = (record.end - record.start) if (record.start and record.end) else None

    prev_record = QTL.objects.filter(pk__lt=pk).order_by('-pk').first()
    next_record = QTL.objects.filter(pk__gt=pk).order_by('pk').first()

    chrom_json = '[]'
    annotation_json = '{}'
    has_location = False
    locus_label = ''

    if record.assembly and record.chromosome:
        chrs = list(
            Chromosome.objects.filter(assembly=record.assembly)
            .exclude(length__lt=500000)
            .order_by('-length')[:20]
        )
        acc_to_label = {c.name: f'Chr{i+1}' for i, c in enumerate(chrs)}
        chrom_list = [{'name': acc_to_label[c.name], 'length': c.length} for c in chrs if c.length]
        chrom_json = _json.dumps(chrom_list)

        if record.chromosome.name in acc_to_label:
            has_location = True
            locus_label = acc_to_label[record.chromosome.name]
            annotation_json = _json.dumps({
                'chr':   locus_label,
                'start': record.start or 0,
                'stop':  record.end or 0,
                'name':  record.name,
                'trait': record.trait,
                'cat':   record.trait_category,
            })

    context = {
        'study':                study,
        'record':               record,
        'candidate_genes_list': candidate_genes_list,
        'references_list':      references_list,
        'interval_size':        interval_size,
        'prev_record':          prev_record,
        'next_record':          next_record,
        'chrom_json':           chrom_json,
        'annotation_json':      annotation_json,
        'has_location':         has_location,
        'locus_label':          locus_label,
    }
    return render(request, 'genome/qtl_detail.html', context)


def passport_viewer(request):
    from collections import Counter
    query      = request.GET.get('q', '').strip()
    species_id = request.GET.get('species', '')
    country    = request.GET.get('country', '')
    col_type   = request.GET.get('type', '')

    qs = GermplasmAccession.objects.select_related('species').all()
    if query:
        qs = qs.filter(
            Q(accession_id__icontains=query) |
            Q(accession_name__icontains=query) |
            Q(key_trait__icontains=query) |
            Q(institution__icontains=query)
        )
    if species_id:
        qs = qs.filter(species_id=species_id)
    if country:
        qs = qs.filter(country__icontains=country)
    if col_type:
        qs = qs.filter(collection_type__icontains=col_type)

    total = qs.count()
    country_counts = Counter(qs.values_list('country', flat=True))
    species_counts = Counter(qs.values_list('species_name', flat=True))
    institution_counts = Counter(qs.values_list('institution', flat=True))
    countries_all = sorted(set(
        GermplasmAccession.objects.exclude(country='').values_list('country', flat=True).distinct()
    ))
    types_all = sorted(set(
        GermplasmAccession.objects.exclude(collection_type='').values_list('collection_type', flat=True).distinct()
    ))
    with_molecular = qs.exclude(molecular_data='').count()

    paginator = Paginator(qs, 50)
    page = request.GET.get('page', 1)
    try:
        page_obj = paginator.page(page)
    except (PageNotAnInteger, EmptyPage):
        page_obj = paginator.page(1)

    query_dict = request.GET.copy()
    if 'page' in query_dict:
        del query_dict['page']

    context = {
        'page_obj':           page_obj,
        'total':              total,
        'query':              query,
        'species_id':         species_id,
        'country':            country,
        'col_type':           col_type,
        'species_list':       Species.objects.all(),
        'countries_all':      countries_all,
        'types_all':          types_all,
        'country_counts':     country_counts.most_common(15),
        'species_counts':     species_counts.most_common(15),
        'institution_counts': institution_counts.most_common(10),
        'with_molecular':     with_molecular,
        'query_string':       query_dict.urlencode(),
    }
    return render(request, 'genome/passport.html', context)


def germplasm_detail(request, pk):
    acc = get_object_or_404(GermplasmAccession.objects.select_related('species'), pk=pk)
    prev_acc = GermplasmAccession.objects.filter(pk__lt=pk).order_by('-pk').first()
    next_acc = GermplasmAccession.objects.filter(pk__gt=pk).order_by('pk').first()
    context = {
        'acc': acc,
        'prev_acc': prev_acc,
        'next_acc': next_acc,
    }
    return render(request, 'genome/germplasm_detail.html', context)


def synteny_viewer(request):
    species = Species.objects.all()
    assemblies = GenomeAssembly.objects.select_related('species').all()
    context = {
        'species_list': species,
        'assemblies': assemblies,
        'riparian_status': _riparian_data_status(),
    }
    return render(request, 'genome/synteny_viewer.html', context)


def riparian_viewer(request):
    species = Species.objects.all()
    context = {
        'species_list': species,
        'riparian_status': _riparian_data_status(),
    }
    return render(request, 'genome/riparian_viewer.html', context)


def gene_sequence_download(request, gene_id):
    """Download gene sequence as FASTA file. Supports seq_type: genomic, cds, protein, upstream, downstream."""
    gene = get_object_or_404(Gene.objects.select_related('assembly__species', 'chromosome'), gene_id=gene_id)
    seq_type = request.GET.get('type', 'genomic')
    upstream_len = int(request.GET.get('upstream', 2000))
    downstream_len = int(request.GET.get('downstream', 2000))

    chr_name = gene.chromosome.name if gene.chromosome else 'unknown'
    species_name = gene.assembly.species.name.replace(' ', '_')
    has_fasta = gene.chromosome and assembly_has_fasta(gene.assembly)

    if seq_type == 'protein':
        cds_seq = extract_cds_sequence(gene.assembly, gene) if has_fasta else ''
        seq = translate_cds(cds_seq) if cds_seq else ''
        header = f">{gene.gene_id} protein {species_name} {gene.assembly.assembly_name}"
        filename = f"{gene.gene_id}_protein.fasta"
    elif seq_type == 'cds':
        seq = extract_cds_sequence(gene.assembly, gene) if has_fasta else ''
        header = f">{gene.gene_id} CDS {chr_name}:{gene.start}-{gene.end}({gene.strand}) {species_name}"
        filename = f"{gene.gene_id}_cds.fasta"
    elif seq_type == 'upstream':
        up_start = max(1, gene.start - upstream_len)
        seq = extract_sequence(gene.assembly, chr_name, up_start, gene.start - 1, gene.strand) if has_fasta else ''
        header = f">{gene.gene_id}_upstream_{upstream_len}bp {chr_name}:{up_start}-{gene.start - 1}({gene.strand}) {species_name}"
        filename = f"{gene.gene_id}_upstream_{upstream_len}bp.fasta"
    elif seq_type == 'downstream':
        down_end = gene.end + downstream_len
        seq = extract_sequence(gene.assembly, chr_name, gene.end + 1, down_end, gene.strand) if has_fasta else ''
        header = f">{gene.gene_id}_downstream_{downstream_len}bp {chr_name}:{gene.end + 1}-{down_end}({gene.strand}) {species_name}"
        filename = f"{gene.gene_id}_downstream_{downstream_len}bp.fasta"
    else:
        seq = extract_sequence(gene.assembly, chr_name, gene.start, gene.end, gene.strand) if has_fasta else ''
        header = f">{gene.gene_id} genomic {chr_name}:{gene.start}-{gene.end}({gene.strand}) len={gene.end - gene.start + 1} {species_name}"
        filename = f"{gene.gene_id}_genomic.fasta"

    # Format FASTA (60 chars per line)
    fasta_lines = [header]
    if seq:
        for i in range(0, len(seq), 60):
            fasta_lines.append(seq[i:i+60])
    else:
        fasta_lines.append('# No sequence data available. Requires indexed genome FASTA on server.')
    fasta_content = '\n'.join(fasta_lines) + '\n'

    response = HttpResponse(fasta_content, content_type='text/plain')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


def _published_sequence_files():
    """{assembly_id: {'protein': path, 'cds': path}} for the published protein/CDS files (OrthoFinder manifest)."""
    manifest = os.path.join(settings.BASE_DIR, 'orthology', 'orthofinder', 'orthofinder_assemblies.tsv')
    out = {}
    try:
        with open(manifest, encoding='utf-8') as fh:
            for line in fh:
                parts = line.rstrip('\n').split('\t')
                if len(parts) < 5 or not parts[1].isdigit():
                    continue
                prot = parts[4]
                cds = next((c for c in (prot.replace('.protein.fa', '.cds.fa'), prot.replace('.protein.fasta', '.cds.fasta'))
                            if c != prot and os.path.isfile(c)), None)
                out[int(parts[1])] = {'protein': prot if os.path.isfile(prot) else None, 'cds': cds}
    except OSError:
        pass
    return out


def assembly_bulk_download(request, pk):
    """Whole-assembly protein or CDS FASTA: the published file, unchanged."""
    assembly = get_object_or_404(GenomeAssembly, pk=pk)
    dl_type = request.GET.get('type', 'protein')
    if dl_type not in ('protein', 'cds'):
        raise Http404('Unknown sequence type.')
    path = _published_sequence_files().get(assembly.pk, {}).get(dl_type)
    if not path:
        raise Http404('No published file of this type for this assembly.')
    return FileResponse(open(path, 'rb'), as_attachment=True, filename=os.path.basename(path))
