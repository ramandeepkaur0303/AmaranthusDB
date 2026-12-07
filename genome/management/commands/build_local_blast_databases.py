import os
import shutil
import subprocess
from collections import defaultdict
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from genome.models import Gene, GenomeAssembly, Species
from genome.sequence_utils import assembly_has_fasta, extract_cds_sequence, translate_cds


def sanitize_label(value):
    return ''.join(ch if ch.isalnum() or ch in '._|:-' else '_' for ch in value)


def resolve_blast_executable(base_dir, program):
    env_local = base_dir / '.conda-env' / 'bin' / program
    if env_local.exists():
        return str(env_local)
    found = shutil.which(program)
    if found:
        return found
    bundled = base_dir / 'blast-it' / 'blast+' / 'bin' / program
    if os.name == 'nt':
        bundled = bundled.with_suffix('.exe')
    return str(bundled) if bundled.exists() else None


class Command(BaseCommand):
    help = 'Build nucleotide and protein BLAST databases from locally loaded genome assemblies.'

    def add_arguments(self, parser):
        parser.add_argument('--species-id', type=int, action='append',
                            help='Limit the build to one or more species IDs.')
        parser.add_argument('--skip-makeblastdb', action='store_true',
                            help='Only write FASTA source files; do not run makeblastdb.')
        parser.add_argument('--parse-seqids', action='store_true',
                            help='Pass -parse_seqids to makeblastdb. Disabled by default because AmaranthusDB headers can exceed BLAST local ID limits.')
        parser.add_argument('--nucleotide-only', action='store_true',
                            help='Refresh genome nucleotide databases without rebuilding protein databases.')

    def handle(self, *args, **options):
        species_filter = options.get('species_id') or []
        skip_makeblastdb = options['skip_makeblastdb']
        parse_seqids = options['parse_seqids']
        nucleotide_only = options['nucleotide_only']

        base_dir = Path(__file__).resolve().parents[3]
        blast_root = base_dir / 'blast-it'
        nucl_dir = blast_root / 'dbnucleotide'
        prot_dir = blast_root / 'protein'
        nucl_dir.mkdir(parents=True, exist_ok=True)
        prot_dir.mkdir(parents=True, exist_ok=True)

        assemblies = GenomeAssembly.objects.select_related('species').filter(local_fasta_path__gt='').order_by(
            'species__name', 'assembly_name'
        )
        if species_filter:
            assemblies = assemblies.filter(species_id__in=species_filter)

        assemblies = [asm for asm in assemblies if assembly_has_fasta(asm)]
        if not assemblies:
            raise CommandError('No local assemblies with FASTA paths were found.')

        species_to_assemblies = defaultdict(list)
        for asm in assemblies:
            species_to_assemblies[asm.species_id].append(asm)

        self._write_nucleotide_fastas(nucl_dir, assemblies, species_to_assemblies)
        if not nucleotide_only:
            self._write_protein_fastas(prot_dir, species_to_assemblies)

        if skip_makeblastdb:
            self.stdout.write(self.style.WARNING(
                'FASTA files written. Skipped makeblastdb by request.'
            ))
            return

        makeblastdb = resolve_blast_executable(base_dir, 'makeblastdb')
        if not makeblastdb:
            raise CommandError(
                'makeblastdb is not installed on this server. '
                'Install NCBI BLAST+ or rerun with --skip-makeblastdb.'
            )

        built = 0
        for fa_path in sorted(nucl_dir.glob('*.fa')):
            out_base = fa_path.with_suffix('')
            self._clear_existing_db_files(out_base)
            cmd = [makeblastdb, '-in', str(fa_path), '-dbtype', 'nucl', '-out', str(out_base)]
            if parse_seqids:
                cmd.insert(-2, '-parse_seqids')
            subprocess.run(
                cmd,
                check=True,
                capture_output=True,
                text=True,
            )
            built += 1
            self.stdout.write(self.style.SUCCESS(f'Built nucleotide DB: {out_base.name}'))

        if not nucleotide_only:
            for fa_path in sorted(prot_dir.glob('*.fa')):
                out_base = fa_path.with_suffix('')
                self._clear_existing_db_files(out_base)
                if not self._has_fasta_records(fa_path):
                    self.stdout.write(self.style.WARNING(f'Skipped empty protein FASTA: {fa_path.name}'))
                    continue
                cmd = [makeblastdb, '-in', str(fa_path), '-dbtype', 'prot', '-out', str(out_base)]
                if parse_seqids:
                    cmd.insert(-2, '-parse_seqids')
                subprocess.run(
                    cmd,
                    check=True,
                    capture_output=True,
                    text=True,
                )
                built += 1
                self.stdout.write(self.style.SUCCESS(f'Built protein DB: {out_base.name}'))

        self.stdout.write(self.style.SUCCESS(f'Done. Built {built} BLAST databases.'))

    def _write_nucleotide_fastas(self, nucl_dir, assemblies, species_to_assemblies):
        self.stdout.write('Writing nucleotide FASTA sources ...')
        self._write_combined_genome_fasta(nucl_dir / 'amaranthdb_all_genomes.fa', assemblies)
        for species_id, asm_list in species_to_assemblies.items():
            out_path = nucl_dir / f'species_{species_id}_genomes.fa'
            self._write_combined_genome_fasta(out_path, asm_list)

    def _write_combined_genome_fasta(self, out_path, assemblies):
        with open(out_path, 'w', encoding='utf-8') as out:
            for asm in assemblies:
                prefix = sanitize_label(f'{asm.species.name}|{asm.assembly_name}')
                with open(asm.local_fasta_path, 'r', encoding='utf-8', errors='replace') as src:
                    for line in src:
                        if line.startswith('>'):
                            header = line[1:].strip()
                            out.write(f'>{prefix}|{header}\n')
                        else:
                            out.write(line)
        self.stdout.write(f'  wrote {out_path}')

    def _write_protein_fastas(self, prot_dir, species_to_assemblies):
        self.stdout.write('Writing protein FASTA sources ...')
        all_path = prot_dir / 'amaranthdb_all_proteins.fa'
        with open(all_path, 'w', encoding='utf-8') as out:
            for species_id, asm_list in species_to_assemblies.items():
                species_path = prot_dir / f'species_{species_id}_proteins.fa'
                with open(species_path, 'w', encoding='utf-8') as species_out:
                    for asm in asm_list:
                        genes = Gene.objects.filter(assembly=asm).select_related('chromosome').prefetch_related('transcripts__cds_regions')
                        for gene in genes.iterator():
                            cds = extract_cds_sequence(asm, gene)
                            if not cds:
                                continue
                            protein = translate_cds(cds)
                            if not protein:
                                continue
                            header = sanitize_label(f'{gene.gene_id}|{asm.species.name}|{asm.assembly_name}')
                            record = f'>{header}\n{protein}\n'
                            species_out.write(record)
                            out.write(record)
                self.stdout.write(f'  wrote {species_path}')
        self.stdout.write(f'  wrote {all_path}')

    def _clear_existing_db_files(self, out_base):
        for old in out_base.parent.glob(out_base.name + '.*'):
            if old.suffix != '.fa':
                old.unlink()

    def _has_fasta_records(self, fa_path):
        with open(fa_path, 'r', encoding='utf-8', errors='replace') as handle:
            return any(line.startswith('>') for line in handle)
