#!/usr/bin/env bash
# Download sequence and annotation packages for the public NCBI assemblies.
# The GCF_026212465.1 RefSeq package is used once for its paired GCA record.
set -euo pipefail

ROOT="${1:-/home/kaur23/Documents/Raman/AmaranthusGDB/AmaranthDB/annotation_imports/ncbi}"
CACHE="$ROOT/.archives"
mkdir -p "$ROOT" "$CACHE"

ACCESSIONS=(
  GCA_000180655.1
  GCA_000753965.2
  GCA_019425755.1
  GCA_019776015.1
  GCA_019776075.1
  GCA_025765695.1
  GCF_026212465.1
  GCA_026216705.1
  GCA_048406975.1
  GCA_048987545.1
  GCA_051403035.1
  GCA_051403055.1
  GCA_051800445.1
  GCA_051800465.1
  GCA_051827135.1
  GCA_051912095.1
  GCA_051912115.1
  GCA_051912135.1
  GCA_051912155.1
  GCA_051912195.1
  GCA_051912215.1
  GCA_052058565.1
  GCA_052058705.1
  GCA_052058795.1
  GCA_052058815.1
  GCA_054443075.1
  GCA_054443085.1
  GCA_055266045.1
  GCA_977020195.1
)

INCLUDE='include_annotation_type=GENOME_FASTA&include_annotation_type=GENOME_GFF&include_annotation_type=PROT_FASTA&include_annotation_type=GENOME_GBFF'

printf 'accession\tstatus\tgenome_fasta\tgff3\tprotein_fasta\tgbff\n' > "$ROOT/download_report.tsv"
for accession in "${ACCESSIONS[@]}"; do
  destination="$ROOT/$accession"
  data_dir="$destination/ncbi_dataset/data/$accession"
  archive="$CACHE/$accession.zip"

  if [[ -f "$destination/.complete" ]]; then
    echo "[skip] $accession"
  else
    echo "[download] $accession"
    curl --fail --location --retry 5 --retry-delay 5 --continue-at - \
      "https://api.ncbi.nlm.nih.gov/datasets/v2/genome/accession/$accession/download?$INCLUDE" \
      -o "$archive.part"
    mv "$archive.part" "$archive"
    unzip -tq "$archive" >/dev/null
    mkdir -p "$destination"
    unzip -oq "$archive" -d "$destination"
    (cd "$destination" && md5sum -c md5sum.txt >/dev/null)
    touch "$destination/.complete"
  fi

  genome=$(find "$data_dir" -maxdepth 1 -type f -name '*_genomic.fna' -printf '%f' 2>/dev/null | head -1)
  gff3=$(find "$data_dir" -maxdepth 1 -type f -name 'genomic.gff' -printf '%f' 2>/dev/null | head -1)
  protein=$(find "$data_dir" -maxdepth 1 -type f -name 'protein.faa' -printf '%f' 2>/dev/null | head -1)
  gbff=$(find "$data_dir" -maxdepth 1 -type f -name 'genomic.gbff' -printf '%f' 2>/dev/null | head -1)
  printf '%s\tcomplete\t%s\t%s\t%s\t%s\n' "$accession" "${genome:--}" "${gff3:--}" "${protein:--}" "${gbff:--}" >> "$ROOT/download_report.tsv"
done

cat > "$ROOT/README.md" <<'EOF'
# NCBI assembly downloads

Each accession directory contains a validated NCBI Datasets package with any
available genomic FASTA, GFF3, protein FASTA, and GenBank (`.gbff`) files.

`GCF_026212465.1` is the downloaded RefSeq package for the paired
`GCA_026212465.1` / `GCF_026212465.1` A. tricolor database records.

Use `download_report.tsv` to identify the files that NCBI supplied per
assembly. Genome FASTA + GFF3 + protein FASTA are the synteny inputs. GBFF is
kept for NCBI functional annotations; Pfam, KEGG, and InterPro coverage still
requires importing available identifiers or running a functional-annotation
pipeline for records that lack them.
EOF

echo "Completed ${#ACCESSIONS[@]} NCBI packages in $ROOT"
