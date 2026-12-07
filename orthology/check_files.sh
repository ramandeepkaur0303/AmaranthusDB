#!/usr/bin/env bash
set -u

BASE="/home/kaur23/Documents/Raman/AmaranthusGDB/AmaranthDB/orthology/genomes_annotaion"
TMP_DIR=$(mktemp -d)

trap 'rm -rf "$TMP_DIR"' EXIT

fasta_ids() {
  awk '/^>/{sub(/^>/, ""); split($0, fields, /[[:space:]]/); print fields[1]}' "$1" | sort -u
}

printf "assembly\tprotein_ids\tcds_ids\tprotein_only\tcds_only\tstatus\n"

for ASSEMBLY_DIR in "$BASE"/*; do
  [ -d "$ASSEMBLY_DIR" ] || continue

  ASSEMBLY=$(basename "$ASSEMBLY_DIR")
  PROTEINS=$(find "$ASSEMBLY_DIR" -maxdepth 1 -type f -iname '*protein*.fa*' -print -quit)
  CDS=$(find "$ASSEMBLY_DIR" -maxdepth 1 -type f -iname '*cds*.fa*' -print -quit)

  if [ -z "$PROTEINS" ]; then
    printf "%s\t-\t-\t-\t-\tMISSING protein FASTA\n" "$ASSEMBLY"
    continue
  fi

  if [ -z "$CDS" ]; then
    PROTEIN_COUNT=$(fasta_ids "$PROTEINS" | wc -l | tr -d ' ')
    printf "%s\t%s\t-\t-\t-\tMISSING CDS FASTA\n" "$ASSEMBLY" "$PROTEIN_COUNT"
    continue
  fi

  fasta_ids "$PROTEINS" > "$TMP_DIR/proteins.ids"
  fasta_ids "$CDS" > "$TMP_DIR/cds.ids"

  PROTEIN_COUNT=$(wc -l < "$TMP_DIR/proteins.ids" | tr -d ' ')
  CDS_COUNT=$(wc -l < "$TMP_DIR/cds.ids" | tr -d ' ')
  PROTEIN_ONLY=$(comm -23 "$TMP_DIR/proteins.ids" "$TMP_DIR/cds.ids" | wc -l | tr -d ' ')
  CDS_ONLY=$(comm -23 "$TMP_DIR/cds.ids" "$TMP_DIR/proteins.ids" | wc -l | tr -d ' ')

  if [ "$PROTEIN_ONLY" -eq 0 ] && [ "$CDS_ONLY" -eq 0 ]; then
    STATUS="MATCH"
  else
    STATUS="MISMATCH"
  fi

  printf "%s\t%s\t%s\t%s\t%s\t%s\n" \
    "$ASSEMBLY" "$PROTEIN_COUNT" "$CDS_COUNT" \
    "$PROTEIN_ONLY" "$CDS_ONLY" "$STATUS"
done
