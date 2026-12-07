#!/usr/bin/env bash
set -u

BASE="/home/kaur23/Documents/Raman/AmaranthusGDB/AmaranthDB/orthology/genomes_annotaion"
TMP_DIR=$(mktemp -d)

trap 'rm -rf "$TMP_DIR"' EXIT

fasta_ids() {
  awk '/^>/{sub(/^>/, ""); split($0, fields, /[[:space:]]/); print fields[1]}' "$1" | sort -u
}

gff_feature_ids() {
  local feature_type="$1"
  local gff3_file="$2"

  awk -F '\t' '
    $3 == feature_type {
      count = split($9, attributes, ";")
      for (i = 1; i <= count; i++) {
        if (attributes[i] ~ /^ID=/) {
          sub(/^ID=/, "", attributes[i])
          print attributes[i]
          break
        }
      }
    }
  ' feature_type="$feature_type" "$gff3_file" | sort -u
}

printf "assembly\tprotein_ids\tmrna_ids\tgene_ids\tmatching_feature\tprotein_only\tgff_only\tstatus\n"

for ASSEMBLY_DIR in "$BASE"/*; do
  [ -d "$ASSEMBLY_DIR" ] || continue

  ASSEMBLY=$(basename "$ASSEMBLY_DIR")
  PROTEINS=$(find "$ASSEMBLY_DIR" -maxdepth 1 -type f -iname '*protein*.fa*' -print -quit)
  GFF3=$(find "$ASSEMBLY_DIR" -maxdepth 1 -type f \( -iname '*.gff3' -o -iname '*.gff' \) -print -quit)

  if [ -z "$PROTEINS" ] || [ -z "$GFF3" ]; then
    printf "%s\t-\t-\t-\t-\tMISSING protein FASTA or GFF3\n" "$ASSEMBLY"
    continue
  fi

  fasta_ids "$PROTEINS" > "$TMP_DIR/proteins.ids"
  gff_feature_ids "mRNA" "$GFF3" > "$TMP_DIR/mrna.ids"
  gff_feature_ids "gene" "$GFF3" > "$TMP_DIR/gene.ids"

  PROTEIN_COUNT=$(wc -l < "$TMP_DIR/proteins.ids" | tr -d ' ')
  MRNA_COUNT=$(wc -l < "$TMP_DIR/mrna.ids" | tr -d ' ')
  GENE_COUNT=$(wc -l < "$TMP_DIR/gene.ids" | tr -d ' ')
  MRNA_PROTEIN_ONLY=$(comm -23 "$TMP_DIR/proteins.ids" "$TMP_DIR/mrna.ids" | wc -l | tr -d ' ')
  MRNA_GFF_ONLY=$(comm -23 "$TMP_DIR/mrna.ids" "$TMP_DIR/proteins.ids" | wc -l | tr -d ' ')
  GENE_PROTEIN_ONLY=$(comm -23 "$TMP_DIR/proteins.ids" "$TMP_DIR/gene.ids" | wc -l | tr -d ' ')
  GENE_GFF_ONLY=$(comm -23 "$TMP_DIR/gene.ids" "$TMP_DIR/proteins.ids" | wc -l | tr -d ' ')

  if [ "$MRNA_PROTEIN_ONLY" -eq 0 ] && [ "$MRNA_GFF_ONLY" -eq 0 ]; then
    FEATURE="mRNA"
    PROTEIN_ONLY="$MRNA_PROTEIN_ONLY"
    GFF_ONLY="$MRNA_GFF_ONLY"
    STATUS="MATCH"
  elif [ "$GENE_PROTEIN_ONLY" -eq 0 ] && [ "$GENE_GFF_ONLY" -eq 0 ]; then
    FEATURE="gene"
    PROTEIN_ONLY="$GENE_PROTEIN_ONLY"
    GFF_ONLY="$GENE_GFF_ONLY"
    STATUS="MATCH"
  elif [ "$GENE_PROTEIN_ONLY" -eq 0 ]; then
    FEATURE="gene"
    PROTEIN_ONLY="$GENE_PROTEIN_ONLY"
    GFF_ONLY="$GENE_GFF_ONLY"
    STATUS="PROTEIN_SUBSET_OF_GENE_IDS"
  else
    FEATURE="none"
    PROTEIN_ONLY="$MRNA_PROTEIN_ONLY"
    GFF_ONLY="$MRNA_GFF_ONLY"
    STATUS="MISMATCH"
  fi

  printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" \
    "$ASSEMBLY" "$PROTEIN_COUNT" "$MRNA_COUNT" "$GENE_COUNT" \
    "$FEATURE" "$PROTEIN_ONLY" "$GFF_ONLY" "$STATUS"
done
