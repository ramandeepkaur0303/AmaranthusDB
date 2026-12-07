#!/usr/bin/env bash
# Download public CoGe genome FASTA and generated GFF3 exports for the
# Montgomery et al. Amaranthus assemblies registered in AmaranthDB.
set -euo pipefail

ROOT="${1:-/home/kaur23/Documents/Raman/AmaranthusGDB/AmaranthDB/annotation_imports/coge}"
mkdir -p "$ROOT"

declare -A GENOMES=(
  [COGE_56882]=56882
  [COGE_56678]=56678
  [COGE_57896]=57896
  [COGE_57427]=57427
  [COGE_57429]=57429
  [COGE_55760]=55760
)

printf 'accession\tcoge_genome_id\tgenome_fasta\tgff3\n' > "$ROOT/download_report.tsv"
for accession in COGE_56882 COGE_56678 COGE_57896 COGE_57427 COGE_57429 COGE_55760; do
  gid="${GENOMES[$accession]}"
  destination="$ROOT/$accession"
  fasta="$destination/genome.fa"
  gff="$destination/genes.gff3"
  mkdir -p "$destination"

  if [[ ! -s "$fasta" ]]; then
    echo "[download FASTA] $accession (CoGe $gid)"
    curl --fail --location --retry 5 --retry-delay 5 \
      "https://genomevolution.org/coge/api/v1/genomes/$gid/sequence" \
      -o "$fasta"
  fi

  if [[ ! -s "$gff" ]]; then
    echo "[download GFF3] $accession (CoGe $gid)"
    gff_path=$(curl --fail --location --retry 5 --retry-delay 5 --silent --show-error \
      "https://genomevolution.org/coge/GenomeInfo.pl?fname=get_gff&gid=$gid&id_type=name&cds=0&annos=1&nu=1&upa=1" \
      | jq -r '.files[0]')
    test -n "$gff_path" && test "$gff_path" != 'null'
    curl --fail --location --retry 5 --retry-delay 5 \
      "https://genomevolution.org$gff_path" \
      -o "$gff"
  fi

  grep -q '^>' "$fasta"
  grep -q '^##gff-version' "$gff"
  printf '%s\t%s\t%s\t%s\n' "$accession" "$gid" "$(basename "$fasta")" "$(basename "$gff")" >> "$ROOT/download_report.tsv"
done

cat > "$ROOT/README.md" <<'EOF'
# CoGe assembly downloads

These folders contain public CoGe genome FASTA files and GFF3 exports for the
six Montgomery et al. Amaranthus CoGe records. CoGe produces a GFF3 export but
does not publish a corresponding protein FASTA endpoint for these records.

Before using a CoGe record in OrthoFinder or MCScanX, derive or obtain a
protein FASTA and validate that its identifiers match the selected GFF3 IDs.
EOF

echo "Completed CoGe downloads in $ROOT"
