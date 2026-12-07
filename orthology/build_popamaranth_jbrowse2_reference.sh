#!/usr/bin/env bash
set -euo pipefail

# Rebuild the published A. hypochondriacus v2.0 reference FASTA from the
# JBrowse 1 static chunks so the VCF/BigWig coordinates remain unchanged.
project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source_root="$project_root/static/popamaranth/data/seq"
output_dir="$project_root/static/popamaranth/data/jbrowse2_reference"
output_fasta="$output_dir/Ahypochondriacus_v2_population_reference.fa"
bgzip_bin="${BGZIP_BIN:-bgzip}"
samtools_bin="${SAMTOOLS_BIN:-samtools}"

command -v jq >/dev/null || { echo 'jq is required.' >&2; exit 1; }
command -v "$bgzip_bin" >/dev/null || { echo 'bgzip is required.' >&2; exit 1; }
command -v "$samtools_bin" >/dev/null || { echo 'samtools is required.' >&2; exit 1; }
test -f "$source_root/refSeqs.json" || { echo "Missing $source_root/refSeqs.json" >&2; exit 1; }

mkdir -p "$output_dir"
tmp_fasta="$output_fasta.tmp"
trap 'rm -f "$tmp_fasta"' EXIT

: > "$tmp_fasta"
while IFS=$'\t' read -r reference_name reference_length; do
    printf '>%s\n' "$reference_name" >> "$tmp_fasta"
    mapfile -t chunks < <(
        find "$source_root" -type f -name "${reference_name}-*.txt" -printf '%p\n' |
            while IFS= read -r chunk; do
                number="${chunk##*-}"
                number="${number%.txt}"
                printf '%012d\t%s\n' "$number" "$chunk"
            done |
            sort -n -k1,1 |
            cut -f2-
    )
    if ((${#chunks[@]} == 0)); then
        echo "No sequence chunks found for $reference_name" >&2
        exit 1
    fi
    for chunk in "${chunks[@]}"; do
        tr -d '\r\n' < "$chunk" >> "$tmp_fasta"
    done
    printf '\n' >> "$tmp_fasta"
    observed_length=$(tail -n 1 "$tmp_fasta" | tr -d '\n' | wc -c)
    if [[ "$observed_length" -ne "$reference_length" ]]; then
        echo "Length mismatch for $reference_name: expected $reference_length, found $observed_length" >&2
        exit 1
    fi
done < <(jq -r '.[] | [.name, .length] | @tsv' "$source_root/refSeqs.json")

mv "$tmp_fasta" "$output_fasta"
trap - EXIT
"$bgzip_bin" -f -@ "${THREADS:-4}" "$output_fasta"
"$samtools_bin" faidx "${output_fasta}.gz"
echo "Created ${output_fasta}.gz, ${output_fasta}.gz.fai, and ${output_fasta}.gz.gzi"
