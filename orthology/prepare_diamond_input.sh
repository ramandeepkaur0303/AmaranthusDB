#!/usr/bin/env bash
set -euo pipefail

BASE="/home/kaur23/Documents/Raman/AmaranthusGDB/AmaranthDB/orthology/genomes_annotaion"
OUTPUT_DIR="/home/kaur23/Documents/Raman/AmaranthusGDB/AmaranthDB/orthology/diamond"
POSITIONS_DIR="/home/kaur23/Documents/Raman/AmaranthusGDB/AmaranthDB/orthology/mcscanx_positions"
NAMESPACED_POSITIONS_DIR="$OUTPUT_DIR/mcscanx_positions_namespaced"
COMBINED_FASTA="$OUTPUT_DIR/amaranthus_all_proteins.fa"
ALL_IDS="$OUTPUT_DIR/amaranthus_all_protein_ids.txt"

mkdir -p "$OUTPUT_DIR"
mkdir -p "$NAMESPACED_POSITIONS_DIR"
rm -f "$NAMESPACED_POSITIONS_DIR"/*.gff
rm -f "$COMBINED_FASTA" "$ALL_IDS"

for ASSEMBLY_DIR in "$BASE"/*; do
  [ -d "$ASSEMBLY_DIR" ] || continue

  ASSEMBLY=$(basename "$ASSEMBLY_DIR")
  PROTEINS=$(find "$ASSEMBLY_DIR" -maxdepth 1 -type f -iname '*protein*.fa*' -print -quit)
  POSITION_FILE="$POSITIONS_DIR/$ASSEMBLY.gff"

  if [ -z "$PROTEINS" ]; then
    printf 'Missing protein FASTA: %s\n' "$ASSEMBLY" >&2
    exit 1
  fi

  if [ ! -f "$POSITION_FILE" ]; then
    printf 'Missing MCScanX position file: %s\n' "$POSITION_FILE" >&2
    exit 1
  fi

  # Prefix IDs with the assembly name so haplotypes with shared IDs remain distinct.
  awk -v assembly="$ASSEMBLY" '/^>/ {sub(/^>/, ">" assembly "|"); print; next} {print}' "$PROTEINS" \
    >> "$COMBINED_FASTA"
  awk -v assembly="$ASSEMBLY" '/^>/{sub(/^>/, "", $0); sub(/[[:space:]].*/, "", $0); print assembly "|" $0}' "$PROTEINS" \
    >> "$ALL_IDS"
  awk -v assembly="$ASSEMBLY" 'BEGIN { FS = OFS = "\t" } { $2 = assembly "|" $2; print }' "$POSITION_FILE" \
    > "$NAMESPACED_POSITIONS_DIR/$ASSEMBLY.gff"
done

LC_ALL=C sort "$ALL_IDS" -o "$ALL_IDS"
DUPLICATES=$(LC_ALL=C uniq -d "$ALL_IDS" | wc -l | tr -d ' ')
PROTEIN_COUNT=$(wc -l < "$ALL_IDS" | tr -d ' ')

if [ "$DUPLICATES" -ne 0 ]; then
  printf 'Found %s duplicate namespaced protein IDs. Input files need investigation.\n' "$DUPLICATES" >&2
  LC_ALL=C uniq -d "$ALL_IDS" > "$OUTPUT_DIR/duplicate_protein_ids.txt"
  exit 1
fi

printf 'Combined FASTA: %s\n' "$COMBINED_FASTA"
printf 'Namespaced MCScanX positions: %s\n' "$NAMESPACED_POSITIONS_DIR"
printf 'Protein IDs: %s\n' "$PROTEIN_COUNT"
printf 'Duplicate IDs: 0\n'
