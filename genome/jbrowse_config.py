import os
import re

from .seqid_aliases import alias_file_path


def jbrowse_assembly_name(assembly):
    accession = assembly.assembly_accession or f'assembly_{assembly.pk}'
    label = f'{assembly.species.name}_{assembly.assembly_name}_{accession}'
    return re.sub(r'[^A-Za-z0-9_.-]+', '_', label).strip('_')


def assembly_file_path(assembly, file_type):
    if file_type == 'fasta':
        return assembly.local_fasta_path
    if file_type == 'fai':
        return f'{assembly.local_fasta_path}.fai' if assembly.local_fasta_path else ''
    if file_type == 'gff3':
        return assembly.local_gff3_path
    if file_type == 'aliases':
        return alias_file_path(assembly)
    return ''


def build_jbrowse_config(assemblies):
    config_assemblies = []
    tracks = []
    for assembly in assemblies:
        fasta_path = assembly_file_path(assembly, 'fasta')
        fai_path = assembly_file_path(assembly, 'fai')
        if not fasta_path or not fai_path or not os.path.exists(fasta_path) or not os.path.exists(fai_path):
            continue

        name = jbrowse_assembly_name(assembly)
        display_name = f'{assembly.species.name} - {assembly.assembly_name}'
        assembly_config = {
            'name': name,
            'displayName': display_name,
            'sequence': {
                'type': 'ReferenceSequenceTrack',
                'trackId': f'{name}-ReferenceSequenceTrack',
                'adapter': {
                    'type': 'IndexedFastaAdapter',
                    'fastaLocation': {
                        'uri': f'/genome/jbrowse/assemblies/{assembly.pk}/fasta/',
                        'locationType': 'UriLocation',
                    },
                    'faiLocation': {
                        'uri': f'/genome/jbrowse/assemblies/{assembly.pk}/fai/',
                        'locationType': 'UriLocation',
                    },
                },
            },
        }
        # FASTA and annotation name the sequences differently (e.g. A. cruentus: CM033450.1 vs chr01).
        if assembly_file_path(assembly, 'aliases'):
            assembly_config['refNameAliases'] = {
                'adapter': {
                    'type': 'RefNameAliasAdapter',
                    'location': {
                        'uri': f'/genome/jbrowse/assemblies/{assembly.pk}/aliases/',
                        'locationType': 'UriLocation',
                    },
                },
            }
        config_assemblies.append(assembly_config)

        gff3_path = assembly_file_path(assembly, 'gff3')
        if gff3_path and os.path.exists(gff3_path):
            tracks.append({
                'type': 'FeatureTrack',
                'trackId': f'{name}-Genes',
                'name': f'{display_name} genes',
                'assemblyNames': [name],
                'adapter': {
                    'type': 'Gff3Adapter',
                    'gffLocation': {
                        'uri': f'/genome/jbrowse/assemblies/{assembly.pk}/gff3/',
                        'locationType': 'UriLocation',
                    },
                },
            })

    return {
        'assemblies': config_assemblies,
        'tracks': tracks,
        'defaultSession': {
            'name': 'AmaranthusDB',
            'view': {
                'id': 'amaranthdb-linear-genome-view',
                'type': 'LinearGenomeView',
            },
        },
    }
