#!/usr/bin/env bash
# Run eggNOG-mapper once per assembly listed in functional_annotation_assemblies.tsv.
# Results are centralised under functional_annotation/; input FASTA files remain in
# genomes_annotaion/ alongside the GFF3 files used for gene-ID validation.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INPUT_DIR="$ROOT_DIR/genomes_annotaion"
MANIFEST="$ROOT_DIR/functional_annotation_assemblies.tsv"
OUTPUT_DIR="$ROOT_DIR/functional_annotation/eggnog"
DATA_DIR="${EGGNOG_DATA_DIR:-$ROOT_DIR/functional_annotation/eggnog_data}"
THREADS=16
RESUME=0

usage() {
    cat <<'EOF'
Usage: bash run_eggnog_annotation.sh [options]

Options:
  --threads N       CPU threads per assembly (default: 16)
  --data-dir PATH   eggNOG-mapper database directory
  --output-dir PATH Results directory
  --resume          Skip assemblies with an existing .emapper.annotations file
  --help            Show this message

Before running, install eggNOG-mapper and download its data with:
  download_eggnog_data.py --data_dir PATH
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --threads) THREADS="$2"; shift 2 ;;
        --data-dir) DATA_DIR="$2"; shift 2 ;;
        --output-dir) OUTPUT_DIR="$2"; shift 2 ;;
        --resume) RESUME=1; shift ;;
        --help) usage; exit 0 ;;
        *) printf 'Unknown option: %s\n' "$1" >&2; usage >&2; exit 2 ;;
    esac
done

command -v emapper.py >/dev/null || {
    printf 'emapper.py was not found. Activate the functional-annotation conda environment first.\n' >&2
    exit 1
}
[[ -s "$MANIFEST" ]] || { printf 'Missing manifest: %s\n' "$MANIFEST" >&2; exit 1; }
[[ -d "$DATA_DIR" ]] || { printf 'Missing eggNOG data directory: %s\n' "$DATA_DIR" >&2; exit 1; }
mkdir -p "$OUTPUT_DIR"

while IFS=$'\t' read -r assembly_id folder; do
    [[ -z "$assembly_id" || "$assembly_id" == \#* ]] && continue
    fasta="$INPUT_DIR/$folder/proteins.fa"
    prefix="$folder"
    result="$OUTPUT_DIR/$prefix.emapper.annotations"
    [[ -s "$fasta" ]] || { printf 'Missing proteins.fa: %s\n' "$fasta" >&2; exit 1; }
    if [[ "$RESUME" == 1 && -s "$result" ]]; then
        printf 'Skipping %s (existing result)\n' "$folder"
        continue
    fi
    printf 'Annotating assembly %s: %s\n' "$assembly_id" "$folder"
    emapper.py \
        -i "$fasta" \
        --itype proteins \
        --output "$prefix" \
        --output_dir "$OUTPUT_DIR" \
        --data_dir "$DATA_DIR" \
        --cpu "$THREADS" \
        --override
done < "$MANIFEST"
