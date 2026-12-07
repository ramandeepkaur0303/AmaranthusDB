"""
Generate JBrowse2 config.json from database assemblies.
Creates assembly entries for all genomes that have local FASTA files indexed.
"""
import json
import os
from django.core.management.base import BaseCommand
from django.conf import settings
from genome.models import GenomeAssembly, Chromosome


class Command(BaseCommand):
    help = 'Generate JBrowse2 config.json from database assemblies'

    def add_arguments(self, parser):
        parser.add_argument('--output', default=None,
                            help='Output path for config.json (default: static/jbrowse2/config.json)')
        parser.add_argument('--base-url', default='/static/jbrowse2/data',
                            help='Base URL for data files served by Django')

    def handle(self, *args, **options):
        output_path = options['output'] or os.path.join(
            settings.BASE_DIR, 'static', 'jbrowse2', 'config.json')
        base_url = options['base_url']

        assemblies_config = []
        tracks_config = []

        all_assemblies = GenomeAssembly.objects.select_related('species').filter(
            local_fasta_path__gt=''
        )

        for asm in all_assemblies:
            fasta_path = asm.local_fasta_path
            fai_path = fasta_path + '.fai'

            if not os.path.exists(fasta_path):
                self.stdout.write(self.style.WARNING(
                    f'  SKIP {asm.assembly_name}: FASTA not found at {fasta_path}'))
                continue

            # Index FASTA if .fai doesn't exist
            if not os.path.exists(fai_path):
                self.stdout.write(f'  Indexing {asm.assembly_name}...')
                try:
                    import pysam
                    pysam.faidx(fasta_path)
                except ImportError:
                    try:
                        from pyfaidx import Fasta
                        Fasta(fasta_path)
                    except Exception as e:
                        self.stdout.write(self.style.WARNING(
                            f'  SKIP {asm.assembly_name}: indexing failed: {e}'))
                        continue

            asm_id = f'{asm.species.name.replace(" ", "_")}_{asm.assembly_name}'.replace('.', '_')
            display_name = f'{asm.species.name} — {asm.assembly_name}'

            # Determine if gzipped
            is_gzipped = fasta_path.endswith('.gz')

            # Build assembly config using local file adapter
            if is_gzipped:
                adapter = {
                    'type': 'BgzipFastaAdapter',
                    'fastaLocation': {'uri': fasta_path.replace('\\', '/'), 'locationType': 'LocalPathLocation'},
                    'faiLocation': {'uri': fai_path.replace('\\', '/'), 'locationType': 'LocalPathLocation'},
                    'gziLocation': {'uri': fasta_path.replace('\\', '/') + '.gzi', 'locationType': 'LocalPathLocation'},
                }
            else:
                adapter = {
                    'type': 'IndexedFastaAdapter',
                    'fastaLocation': {'uri': fasta_path.replace('\\', '/'), 'locationType': 'LocalPathLocation'},
                    'faiLocation': {'uri': fai_path.replace('\\', '/'), 'locationType': 'LocalPathLocation'},
                }

            assembly_entry = {
                'name': asm_id,
                'displayName': display_name,
                'sequence': {
                    'type': 'ReferenceSequenceTrack',
                    'trackId': f'{asm_id}-ReferenceSequenceTrack',
                    'adapter': adapter,
                },
            }
            assemblies_config.append(assembly_entry)

            # Add GFF3 gene track if available
            gff_path = asm.local_gff3_path
            if gff_path and os.path.exists(gff_path):
                track_entry = {
                    'type': 'FeatureTrack',
                    'trackId': f'{asm_id}-genes',
                    'name': 'Gene annotations',
                    'assemblyNames': [asm_id],
                    'adapter': {
                        'type': 'Gff3Adapter',
                        'gffLocation': {'uri': gff_path.replace('\\', '/'), 'locationType': 'LocalPathLocation'},
                    },
                }
                tracks_config.append(track_entry)

            self.stdout.write(self.style.SUCCESS(
                f'  {display_name} — configured'
                + (' + GFF3 track' if gff_path and os.path.exists(gff_path) else '')
            ))

        config = {
            'assemblies': assemblies_config,
            'tracks': tracks_config,
            'defaultSession': {
                'name': 'Default',
                'view': {
                    'id': 'linearGenomeView',
                    'type': 'LinearGenomeView',
                },
            },
        }

        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, 'w') as f:
            json.dump(config, f, indent=2)

        self.stdout.write(self.style.SUCCESS(
            f'\nJBrowse2 config written to {output_path}'
            f'\n  {len(assemblies_config)} assemblies, {len(tracks_config)} tracks'
        ))
