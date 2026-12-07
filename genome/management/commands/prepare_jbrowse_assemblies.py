import gzip
import shutil
import urllib.parse
import urllib.request
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from genome.models import GenomeAssembly


class Command(BaseCommand):
    help = 'Prepare genome assemblies for JBrowse by downloading FASTA files and creating .fai indexes.'

    def add_arguments(self, parser):
        parser.add_argument('--assembly-id', type=int, action='append',
                            help='Limit processing to one or more GenomeAssembly primary keys.')
        parser.add_argument('--download-missing', action='store_true',
                            help='Download FASTA files from fasta_url when local_fasta_path is empty.')
        parser.add_argument('--report-only', action='store_true',
                            help='Only report availability; do not download, index, or update records.')

    def handle(self, *args, **options):
        assembly_ids = options.get('assembly_id') or []
        download_missing = options['download_missing']
        report_only = options['report_only']

        assemblies = GenomeAssembly.objects.select_related('species').order_by(
            'species__name', 'assembly_name'
        )
        if assembly_ids:
            assemblies = assemblies.filter(pk__in=assembly_ids)

        base_dir = Path(__file__).resolve().parents[3]
        download_root = base_dir / 'media' / 'downloads' / 'genomes' / 'ncbi'

        ready = indexed = downloaded = missing = 0
        for assembly in assemblies:
            fasta_path = Path(assembly.local_fasta_path) if assembly.local_fasta_path else None

            if not fasta_path:
                if not download_missing or not assembly.fasta_url:
                    missing += 1
                    self.stdout.write(
                        self.style.WARNING(
                            f'MISSING_FASTA\t{assembly.pk}\t{assembly.species.name}\t'
                            f'{assembly.assembly_name}\t{assembly.fasta_url or "-"}'
                        )
                    )
                    continue
                if report_only:
                    missing += 1
                    self.stdout.write(
                        f'WOULD_DOWNLOAD\t{assembly.pk}\t{assembly.species.name}\t'
                        f'{assembly.assembly_name}\t{assembly.fasta_url}'
                    )
                    continue

                fasta_path = self._download_fasta(assembly, download_root)
                assembly.local_fasta_path = str(fasta_path)
                assembly.save(update_fields=['local_fasta_path'])
                downloaded += 1
                self.stdout.write(self.style.SUCCESS(f'DOWNLOADED\t{assembly.pk}\t{fasta_path}'))

            if not fasta_path.exists():
                missing += 1
                self.stdout.write(
                    self.style.WARNING(f'MISSING_FILE\t{assembly.pk}\t{fasta_path}')
                )
                continue

            fai_path = Path(f'{fasta_path}.fai')
            if fai_path.exists() and fai_path.stat().st_mtime >= fasta_path.stat().st_mtime:
                ready += 1
                self.stdout.write(f'READY\t{assembly.pk}\t{assembly.assembly_name}')
                continue

            if report_only:
                missing += 1
                self.stdout.write(f'WOULD_INDEX\t{assembly.pk}\t{fasta_path}')
                continue

            self._build_fai(fasta_path)
            indexed += 1
            self.stdout.write(self.style.SUCCESS(f'INDEXED\t{assembly.pk}\t{fai_path}'))

        self.stdout.write(
            self.style.SUCCESS(
                f'Done. ready={ready} indexed={indexed} downloaded={downloaded} missing={missing}'
            )
        )

    def _download_fasta(self, assembly, download_root):
        url = assembly.fasta_url
        parsed = urllib.parse.urlparse(url)
        filename = Path(parsed.path).name
        if not filename:
            raise CommandError(f'Cannot determine file name from URL: {url}')
        if filename.endswith('.gz'):
            filename = filename[:-3]

        target_dir = download_root / (assembly.assembly_accession or f'assembly_{assembly.pk}')
        target_dir.mkdir(parents=True, exist_ok=True)
        target_path = target_dir / filename
        tmp_path = target_path.with_suffix(target_path.suffix + '.tmp')

        with urllib.request.urlopen(url, timeout=120) as response:
            source = gzip.GzipFile(fileobj=response) if url.endswith('.gz') else response
            with open(tmp_path, 'wb') as out:
                shutil.copyfileobj(source, out)
        tmp_path.replace(target_path)
        return target_path

    def _build_fai(self, fasta_path):
        from pyfaidx import Fasta

        Fasta(str(fasta_path), rebuild=True)
