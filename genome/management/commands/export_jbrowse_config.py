import json
from pathlib import Path

from django.core.management.base import BaseCommand

from genome.jbrowse_config import build_jbrowse_config
from genome.models import GenomeAssembly


class Command(BaseCommand):
    help = 'Export the current JBrowse config into static/jbrowse2/config.json.'

    def handle(self, *args, **options):
        base_dir = Path(__file__).resolve().parents[3]
        out_path = base_dir / 'static' / 'jbrowse2' / 'config.json'
        assemblies = GenomeAssembly.objects.select_related('species').all()
        config = build_jbrowse_config(assemblies)
        out_path.write_text(json.dumps(config, indent=2), encoding='utf-8')
        self.stdout.write(
            self.style.SUCCESS(
                f'Wrote {len(config["assemblies"])} assemblies to {out_path}'
            )
        )
