"""Import tabular QTL records from the AmaranthQTLdb repository.

The upstream project has changed its column names over time, so this importer
matches common header variants instead of depending on one checked-in export.
It accepts CSV, TSV, JSON (a list of records), or a directory containing them.
"""
import csv
import hashlib
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from genome.models import Chromosome, GenomeAssembly, QTL, Species


UPSTREAM_URL = 'https://github.com/ank-man/AmaranthQTLdb'
SUPPORTED_SUFFIXES = {'.csv', '.tsv', '.tab', '.json'}


def clean_header(value):
    return ''.join(char for char in str(value).lower() if char.isalnum())


def value(row, *aliases):
    for alias in aliases:
        item = row.get(clean_header(alias), '')
        if item not in (None, ''):
            return str(item).strip()
    return ''


def number(raw, integer=False):
    if raw in (None, '', '-', 'NA', 'N/A', 'None'):
        return None
    try:
        converted = float(str(raw).replace(',', '').replace('%', '').strip())
        return int(converted) if integer else converted
    except (TypeError, ValueError):
        return None


def normalise_species(value):
    value = value.strip()
    return f'Amaranthus {value[3:]}' if value.startswith('A. ') else value


def category(trait, supplied):
    supplied = supplied.lower().strip()
    choices = {key for key, _ in QTL.TRAIT_CATEGORY_CHOICES}
    if supplied in choices:
        return supplied
    source_categories = {
        'phenology': 'flowering', 'pigmentation': 'morphology',
        'plant architecture': 'morphology', 'herbicide resistance': 'resistance',
        'seed minerals': 'quality', 'seed protein': 'quality',
        'seed dormancy': 'quality', 'sex determination': 'other',
    }
    if supplied in source_categories:
        return source_categories[supplied]
    text = f'{supplied} {trait}'.lower()
    groups = {
        'resistance': ('resistance', 'disease', 'pest', 'herbicide'),
        'yield': ('yield', 'biomass', 'grain weight', 'seed weight'),
        'quality': ('quality', 'protein', 'oil', 'starch', 'betalain'),
        'flowering': ('flower', 'maturity', 'heading', 'bolting'),
        'abiotic': ('drought', 'salt', 'heat', 'cold', 'stress'),
        'morphology': ('height', 'morphology', 'branch', 'leaf', 'stem'),
    }
    return next((key for key, terms in groups.items() if any(term in text for term in terms)), 'other')


def record_type(raw):
    raw = raw.strip().lower()
    if raw == 'qtl':
        return 'QTL'
    if raw.startswith('gwas'):
        return 'GWAS'
    if raw.startswith('bsa'):
        return 'BSA'
    if raw.startswith('mendelian'):
        return 'Mendelian'
    if raw.startswith('sex-linked'):
        return 'Sex-linked'
    if raw.startswith('resistance gene'):
        return 'Resistance gene'
    return 'Other'


class Command(BaseCommand):
    help = 'Import QTL records exported from AmaranthQTLdb (CSV, TSV, or JSON).'

    def add_arguments(self, parser):
        parser.add_argument('--source', required=True, help='QTL data file or checkout directory')
        parser.add_argument('--dry-run', action='store_true', help='Validate input without saving records')
        parser.add_argument('--source-url', default=UPSTREAM_URL, help='Provenance URL saved with each record')
        parser.add_argument('--database', default='AmaranthQTLdb', help='Source label saved with each record')

    def _files(self, source):
        path = Path(source)
        if not path.exists():
            raise CommandError(f'Source does not exist: {path}')
        files = [path] if path.is_file() else sorted(p for p in path.rglob('*') if p.suffix.lower() in SUPPORTED_SUFFIXES)
        if not files:
            raise CommandError('No CSV, TSV, TAB, or JSON records found in the source.')
        return files

    def _read(self, path):
        if path.suffix.lower() == '.json':
            payload = json.loads(path.read_text(encoding='utf-8-sig'))
            if isinstance(payload, dict):
                payload = next((v for v in payload.values() if isinstance(v, list)), [])
            if not isinstance(payload, list):
                raise CommandError(f'{path}: JSON must be a list of records.')
            return [dict((clean_header(k), v) for k, v in row.items()) for row in payload if isinstance(row, dict)]
        with path.open(encoding='utf-8-sig', newline='') as handle:
            sample = handle.read(4096)
            handle.seek(0)
            delimiter = '\t' if path.suffix.lower() in {'.tsv', '.tab'} else csv.Sniffer().sniff(sample, delimiters=',;\t').delimiter
            return [{clean_header(k): v for k, v in row.items()} for row in csv.DictReader(handle, delimiter=delimiter)]

    def _resolve_location(self, species_name, assembly_name, chromosome_name):
        species = None
        if species_name:
            species = Species.objects.filter(name__iexact=species_name).first() or Species.objects.filter(name__icontains=species_name).first()
        assemblies = GenomeAssembly.objects.all()
        if assembly_name:
            assembly = (assemblies.filter(assembly_name__iexact=assembly_name).first()
                        or assemblies.filter(assembly_accession__iexact=assembly_name).first())
        elif species:
            assembly = assemblies.filter(species=species, is_reference=True).first() or assemblies.filter(species=species).first()
        else:
            assembly = None
        chromosome = None
        if assembly and chromosome_name:
            chromosome = Chromosome.objects.filter(assembly=assembly, name__iexact=chromosome_name).first()
        return assembly, chromosome

    def handle(self, *args, **options):
        files = self._files(options['source'])
        created = updated = skipped = 0
        for path in files:
            for row_number, row in enumerate(self._read(path), start=2):
                name = value(row, 'qtl_name', 'locus_name', 'qtl', 'name', 'locus', 'marker')
                trait = value(row, 'trait', 'phenotype', 'trait_name')
                if not name and not trait:
                    skipped += 1
                    continue
                external_id = value(row, 'qtl_id', 'qtlid', 'locus_id', 'record_id', 'id', 'accession')
                if not external_id:
                    fingerprint = f'{path.name}:{row_number}:{name}:{trait}'
                    external_id = hashlib.sha1(fingerprint.encode()).hexdigest()[:16]
                chromosome_label = value(row, 'chromosome', 'chr', 'linkage_group', 'lg')
                species_label = normalise_species(value(row, 'species', 'organism'))
                assembly, chromosome = self._resolve_location(
                    species_label, value(row, 'assembly', 'genome', 'reference_genome'),
                    chromosome_label,
                )
                defaults = {
                    'name': name or trait[:200], 'trait': trait, 'species_label': species_label,
                    'record_type': record_type(value(row, 'record_type', 'type')),
                    'trait_category': category(trait, value(row, 'trait_category', 'category', 'trait_class')),
                    'assembly': assembly, 'chromosome': chromosome, 'chromosome_label': chromosome_label,
                    'start': number(value(row, 'start', 'start_bp', 'position_start', 'physical_start'), integer=True),
                    'end': number(value(row, 'end', 'stop', 'end_bp', 'position_end', 'physical_end'), integer=True),
                    'peak_marker': value(row, 'peak_marker', 'marker', 'lead_snp'),
                    'lod_score': number(value(row, 'lod', 'lod_score')),
                    'r2_pve': number(value(row, 'pve', 'r2', 'r_squared', 'phenotypic_variance_explained').replace('\u2010', '-').replace('\u2212', '-')),
                    'flanking_markers': value(row, 'flanking_markers', 'flanking_marker', 'markers'),
                    'candidate_genes': value(row, 'candidate_genes', 'candidate_gene', 'genes'),
                    'references': value(row, 'reference', 'references', 'source', 'doi', 'publication', 'pmid'),
                    'notes': value(row, 'notes', 'description', 'comments', 'note'),
                    'reference_genome': value(row, 'reference_genome', 'reference', 'genome_version'),
                    'peak_bp': number(value(row, 'peak_bp', 'peak_position'), integer=True),
                    'position_cm': value(row, 'position_cm', 'cm', 'position'),
                    'p_value': number(value(row, 'p_value', 'pvalue', 'p').replace('\u2010', '-').replace('\u2212', '-')),
                    'additive_effect': value(row, 'additive_effect', 'additive'),
                    'dominance_effect': value(row, 'dominance_effect', 'dominance'),
                    'population': value(row, 'population', 'cross', 'mapping_population'),
                    'environment': value(row, 'environment', 'env', 'location'),
                    'method': value(row, 'method', 'analysis'),
                    'study_id': value(row, 'study_id', 'study'),
                    'trait_original': value(row, 'trait_original', 'original_trait'),
                    'source_url': options['source_url'],
                }
                if options['dry_run']:
                    exists = QTL.objects.filter(source_database=options['database'], source_record_id=external_id).exists()
                    created += not exists
                    updated += exists
                    continue
                with transaction.atomic():
                    _, was_created = QTL.objects.update_or_create(
                        source_database=options['database'], source_record_id=external_id, defaults=defaults,
                    )
                created += was_created
                updated += not was_created
        mode = 'Validated' if options['dry_run'] else 'Imported'
        self.stdout.write(self.style.SUCCESS(f'{mode}: {created} created, {updated} updated, {skipped} skipped from {len(files)} file(s).'))
