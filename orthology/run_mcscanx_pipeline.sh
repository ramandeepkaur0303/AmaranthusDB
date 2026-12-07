#!/usr/bin/env bash
# Run the complete protein-homology and pairwise MCScanX workflow.
#
# Required input layout:
#   INPUT_DIR/<assembly-label>/proteins.fa
#   INPUT_DIR/<assembly-label>/genes.gff3
#
# Every protein identifier must match either a GFF3 gene ID, mRNA/transcript ID,
# or a CDS protein_id attribute. Assembly labels must not contain '|'.

set -euo pipefail
IFS=$'\n\t'

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
SCRIPT_NAME=$(basename "$0")
ROOT_DIR="${ORTHOLOGY_ROOT:-$SCRIPT_DIR}"
INPUT_OVERRIDE=""
OUTPUT_OVERRIDE=""
THREADS=8
MIN_ANCHORS=5
E_VALUE="1e-5"
MAX_TARGET_SEQS=50
PAIRS_FILE=""
ASSEMBLIES_FILE=""
FORCE=0
DRY_RUN=0
STRICT_IDS=0
PREPARE_ONLY=0

usage() {
    cat <<EOF
Usage:
  $SCRIPT_NAME [options]

Options:
  --root DIR              Orthology root. Default: directory containing this script.
  --input DIR             Override input directory. Default: ROOT/genomes_annotaion.
  --output DIR            Override DIAMOND output directory. Default: ROOT/diamond.
  --assemblies-file FILE  One assembly-directory name per line. Default: all directories.
  --pairs-file FILE       Two assembly names per line, separated by a tab or spaces.
                           Default: run every unique pair of selected assemblies.
  --threads N             DIAMOND CPU threads. Default: 8.
  --min-anchors N         Minimum anchors per MCScanX block. Default: 5.
  --evalue VALUE          DIAMOND and MCScanX e-value threshold. Default: 1e-5.
  --max-target-seqs N     Maximum DIAMOND hits per protein. Default: 50.
  --force                 Rebuild existing generated files in OUTPUT_DIR.
  --strict-ids            Stop when a protein has no matching GFF3 position.
  --prepare-only          Stop after validation, positions, and combined FASTA creation.
  --dry-run               Validate inputs and report planned work without running tools.
  -h, --help              Show this help.

Example:
  bash $SCRIPT_NAME --root /project/AmaranthDB/orthology --threads 32
EOF
}

log() { printf '[%(%F %T)T] %s\n' -1 "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

while [ "$#" -gt 0 ]; do
    case "$1" in
        --root) ROOT_DIR=${2:?}; shift 2 ;;
        --input) INPUT_OVERRIDE=${2:?}; shift 2 ;;
        --output) OUTPUT_OVERRIDE=${2:?}; shift 2 ;;
        --assemblies-file) ASSEMBLIES_FILE=${2:?}; shift 2 ;;
        --pairs-file) PAIRS_FILE=${2:?}; shift 2 ;;
        --threads) THREADS=${2:?}; shift 2 ;;
        --min-anchors) MIN_ANCHORS=${2:?}; shift 2 ;;
        --evalue) E_VALUE=${2:?}; shift 2 ;;
        --max-target-seqs) MAX_TARGET_SEQS=${2:?}; shift 2 ;;
        --force) FORCE=1; shift ;;
        --strict-ids) STRICT_IDS=1; shift ;;
        --prepare-only) PREPARE_ONLY=1; shift ;;
        --dry-run) DRY_RUN=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) die "Unknown option: $1" ;;
    esac
done

INPUT_DIR=${INPUT_OVERRIDE:-"$ROOT_DIR/genomes_annotaion"}
OUTPUT_DIR=${OUTPUT_OVERRIDE:-"$ROOT_DIR/diamond"}
POSITIONS_DIR="$ROOT_DIR/mcscanx_positions"
[ -d "$INPUT_DIR" ] || die "Input directory does not exist: $INPUT_DIR"
[ "$THREADS" -ge 1 ] 2>/dev/null || die '--threads must be a positive integer.'
[ "$MIN_ANCHORS" -ge 2 ] 2>/dev/null || die '--min-anchors must be at least 2.'

for command in awk sort uniq find stat sha256sum diamond MCScanX; do
    command -v "$command" >/dev/null 2>&1 || die "Required command not found in PATH: $command"
done

if [ -n "$ASSEMBLIES_FILE" ]; then
    [ -f "$ASSEMBLIES_FILE" ] || die "Assemblies file not found: $ASSEMBLIES_FILE"
    mapfile -t ASSEMBLIES < <(awk 'NF && $1 !~ /^#/{print $1}' "$ASSEMBLIES_FILE" | LC_ALL=C sort -u)
else
    mapfile -t ASSEMBLIES < <(find "$INPUT_DIR" -mindepth 1 -maxdepth 1 -type d -printf '%f\n' | LC_ALL=C sort)
fi

[ "${#ASSEMBLIES[@]}" -ge 2 ] || die 'At least two assemblies are required.'
declare -A SELECTED_ASSEMBLIES
for assembly in "${ASSEMBLIES[@]}"; do
    SELECTED_ASSEMBLIES[$assembly]=1
done

find_input_file() {
    local directory=$1
    local kind=$2
    if [ "$kind" = protein ]; then
        find "$directory" -maxdepth 1 -type f \
            \( -iname 'proteins.fa' -o -iname 'proteins.faa' -o -iname 'protein.fa' -o -iname 'protein.faa' \) \
            -print -quit
    else
        find "$directory" -maxdepth 1 -type f \
            \( -iname 'genes.gff3' -o -iname 'genes.gff' -o -iname '*.gff3' -o -iname '*.gff' \) \
            -print -quit
    fi
}

declare -A PROTEIN_FILES
declare -A GFF_FILES
for assembly in "${ASSEMBLIES[@]}"; do
    [[ "$assembly" != *'|'* ]] || die "Assembly label contains '|': $assembly"
    assembly_dir="$INPUT_DIR/$assembly"
    [ -d "$assembly_dir" ] || die "Assembly directory not found: $assembly_dir"
    PROTEIN_FILES[$assembly]=$(find_input_file "$assembly_dir" protein)
    GFF_FILES[$assembly]=$(find_input_file "$assembly_dir" gff)
    [ -n "${PROTEIN_FILES[$assembly]}" ] || die "Protein FASTA not found for $assembly"
    [ -n "${GFF_FILES[$assembly]}" ] || die "GFF3/GFF not found for $assembly"
done

# Any new or changed source file requires a new combined DIAMOND search. The
# existing pairwise MCScanX results remain reusable unless --force is requested.
INPUT_SIGNATURE=$(
    for assembly in "${ASSEMBLIES[@]}"; do
        printf '%s\t' "$assembly"
        stat -c '%n\t%s\t%Y' "${PROTEIN_FILES[$assembly]}" "${GFF_FILES[$assembly]}"
    done | sha256sum | awk '{print $1}'
)

if [ "$DRY_RUN" -eq 1 ]; then
    log "Dry run: ${#ASSEMBLIES[@]} assemblies selected."
    printf '%s\n' "${ASSEMBLIES[@]}"
    log 'Inputs passed file-layout validation. No files were written.'
    exit 0
fi

mkdir -p "$OUTPUT_DIR"/{logs,namespaced_positions,pairwise_mcscanx} "$POSITIONS_DIR"
MANIFEST="$OUTPUT_DIR/manifest.tsv"
COMBINED_FASTA="$OUTPUT_DIR/amaranthus_all_proteins.fa"
ALL_IDS="$OUTPUT_DIR/amaranthus_all_protein_ids.txt"
DB="$OUTPUT_DIR/amaranthus_all_proteins.dmnd"
ALL_VS_ALL="$OUTPUT_DIR/amaranthus_all_vs_all.tsv"
CROSS_ASSEMBLY="$OUTPUT_DIR/amaranthus_cross_assembly.tsv"
PAIR_LIST="$OUTPUT_DIR/pairs.tsv"
SIGNATURE_FILE="$OUTPUT_DIR/input_signature.sha256"
REBUILD_ALIGNMENT=0
if [ "$FORCE" -eq 1 ] || [ ! -s "$DB" ] || [ ! -s "$ALL_VS_ALL" ] || [ ! -s "$CROSS_ASSEMBLY" ] || \
   [ ! -f "$SIGNATURE_FILE" ] || [ "$(<"$SIGNATURE_FILE")" != "$INPUT_SIGNATURE" ]; then
    REBUILD_ALIGNMENT=1
fi

printf 'assembly\tprotein_fasta\tgff3\tprotein_ids\tpositioned_ids\tunpositioned_ids\n' > "$MANIFEST"

build_positions() {
    local assembly=$1 proteins=$2 gff=$3 raw_ids=$4 raw_positions=$5 missing_ids=$6
    awk '/^>/ {sub(/^>/, ""); split($0, field, /[[:space:]]/); print field[1]}' "$proteins" \
        | LC_ALL=C sort -u > "$raw_ids"
    [ -s "$raw_ids" ] || die "No FASTA headers found in $proteins"

    awk -F '\t' -v assembly="$assembly" -v missing_ids="$missing_ids" '
        function attr_value(text, key, n, parts, i, prefix) {
            n = split(text, parts, ";")
            prefix = key "="
            for (i = 1; i <= n; i++) {
                if (index(parts[i], prefix) == 1) return substr(parts[i], length(prefix) + 1)
            }
            return ""
        }
        NR == FNR { wanted[$1] = 1; total++; next }
        /^#/ || NF != 9 { next }
        $3 == "mRNA" || $3 == "transcript" {
            id = attr_value($9, "ID")
            if (id != "") { mrna_seq[id] = $1; mrna_start[id] = $4; mrna_end[id] = $5 }
            next
        }
        $3 == "gene" || $3 == "pseudogene" {
            id = attr_value($9, "ID")
            if (id != "") { gene_seq[id] = $1; gene_start[id] = $4; gene_end[id] = $5 }
            next
        }
        $3 == "CDS" {
            protein = attr_value($9, "protein_id")
            parent = attr_value($9, "Parent")
            split(parent, parent_parts, ",")
            if (protein != "" && parent_parts[1] != "" && !(protein in protein_parent)) {
                protein_parent[protein] = parent_parts[1]
            }
        }
        END {
            for (id in wanted) {
                if (id in mrna_seq) {
                    print assembly "|" mrna_seq[id] "\t" assembly "|" id "\t" mrna_start[id] "\t" mrna_end[id]
                    found++
                } else if (id in gene_seq) {
                    print assembly "|" gene_seq[id] "\t" assembly "|" id "\t" gene_start[id] "\t" gene_end[id]
                    found++
                } else if (id in protein_parent && protein_parent[id] in mrna_seq) {
                    parent = protein_parent[id]
                    print assembly "|" mrna_seq[parent] "\t" assembly "|" id "\t" mrna_start[parent] "\t" mrna_end[parent]
                    found++
                } else {
                    print id > missing_ids
                    missing++
                }
            }
            if (missing) {
                printf "Assembly %s: %d protein IDs have no matching GFF3 position.\n", assembly, missing > "/dev/stderr"
            }
        }
    ' "$raw_ids" "$gff" | LC_ALL=C sort -k1,1V -k3,3n > "$raw_positions"
}

: > "$COMBINED_FASTA"
: > "$ALL_IDS"
for assembly in "${ASSEMBLIES[@]}"; do
    proteins=${PROTEIN_FILES[$assembly]}
    gff=${GFF_FILES[$assembly]}
    ids_file="$OUTPUT_DIR/logs/$assembly.protein_ids.txt"
    positions_file="$POSITIONS_DIR/$assembly.gff"
    missing_ids_file="$OUTPUT_DIR/logs/$assembly.unpositioned_protein_ids.txt"
    : > "$missing_ids_file"
    log "Validating and positioning $assembly"
    build_positions "$assembly" "$proteins" "$gff" "$ids_file" "$positions_file" "$missing_ids_file"

    protein_count=$(wc -l < "$ids_file" | tr -d ' ')
    position_count=$(wc -l < "$positions_file" | tr -d ' ')
    missing_count=$(wc -l < "$missing_ids_file" | tr -d ' ')
    [ "$position_count" -gt 0 ] || die "$assembly: no protein IDs could be positioned from its GFF3."
    if [ "$STRICT_IDS" -eq 1 ] && [ "$missing_count" -gt 0 ]; then
        die "$assembly: $missing_count unpositioned proteins. See $missing_ids_file"
    fi
    printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$assembly" "$proteins" "$gff" "$protein_count" "$position_count" "$missing_count" >> "$MANIFEST"
    if [ "$missing_count" -gt 0 ]; then
        log "$assembly: excluding $missing_count unpositioned proteins from DIAMOND and MCScanX"
    fi

    used_ids_file="$OUTPUT_DIR/logs/$assembly.positioned_protein_ids.txt"
    awk -F '\t' '{sub(/^[^|]*[|]/, "", $2); print $2}' "$positions_file" | LC_ALL=C sort -u > "$used_ids_file"

    # Preserve description text after the FASTA identifier, but omit proteins with no GFF3 position.
    awk -v assembly="$assembly" '
        NR == FNR { used[$1] = 1; next }
        /^>/ {
            header = $0
            sub(/^>/, "", header)
            split(header, field, /[[:space:]]/)
            keep = (field[1] in used)
            if (keep) sub(/^>[^[:space:]]+/, ">" assembly "|" field[1])
        }
        keep { print }
    ' "$used_ids_file" "$proteins" >> "$COMBINED_FASTA"
    awk -v assembly="$assembly" '{print assembly "|" $1}' "$used_ids_file" >> "$ALL_IDS"
done

LC_ALL=C sort "$ALL_IDS" -o "$ALL_IDS"
if LC_ALL=C uniq -d "$ALL_IDS" > "$OUTPUT_DIR/duplicate_protein_ids.txt"; [ -s "$OUTPUT_DIR/duplicate_protein_ids.txt" ]; then
    die "Duplicate protein IDs found. See $OUTPUT_DIR/duplicate_protein_ids.txt"
fi

if [ "$PREPARE_ONLY" -eq 1 ]; then
    log "Preparation complete. Manifest: $MANIFEST"
    exit 0
fi

if [ "$REBUILD_ALIGNMENT" -eq 1 ]; then
    log 'Building DIAMOND database'
    diamond makedb --in "$COMBINED_FASTA" --db "$DB" > "$OUTPUT_DIR/logs/diamond_makedb.log" 2>&1
else
    log 'Reusing existing DIAMOND database'
fi

if [ "$REBUILD_ALIGNMENT" -eq 1 ]; then
    log "Running DIAMOND all-versus-all with $THREADS threads"
    diamond blastp --query "$COMBINED_FASTA" --db "$DB" --out "$ALL_VS_ALL.tmp" \
        --outfmt 6 --evalue "$E_VALUE" --max-target-seqs "$MAX_TARGET_SEQS" --sensitive --threads "$THREADS" \
        > "$OUTPUT_DIR/logs/diamond_blastp.log" 2>&1
    mv "$ALL_VS_ALL.tmp" "$ALL_VS_ALL"
else
    log 'Reusing existing DIAMOND all-versus-all results'
fi

if [ "$REBUILD_ALIGNMENT" -eq 1 ]; then
    log 'Retaining only cross-assembly DIAMOND matches'
    awk -F '\t' '
        { split($1, query, "[|]"); split($2, subject, "[|]") }
        query[1] != subject[1] && $1 != $2 { print }
    ' "$ALL_VS_ALL" > "$CROSS_ASSEMBLY.tmp"
    mv "$CROSS_ASSEMBLY.tmp" "$CROSS_ASSEMBLY"
    printf '%s\n' "$INPUT_SIGNATURE" > "$SIGNATURE_FILE"
else
    log 'Reusing existing cross-assembly matches'
fi

if [ -n "$PAIRS_FILE" ]; then
    [ -f "$PAIRS_FILE" ] || die "Pairs file not found: $PAIRS_FILE"
    : > "$PAIR_LIST"
    while IFS=$' \t' read -r assembly_a assembly_b extra; do
        [ -z "${assembly_a:-}" ] && continue
        [[ "$assembly_a" != \#* ]] || continue
        [ -n "${assembly_b:-}" ] || die "Invalid pair line in $PAIRS_FILE: $assembly_a"
        [[ -z "${extra:-}" ]] || die "Pairs file must have exactly two columns: $PAIRS_FILE"
        [[ -n "${SELECTED_ASSEMBLIES[$assembly_a]+set}" ]] || die "Pair assembly not selected: $assembly_a"
        [[ -n "${SELECTED_ASSEMBLIES[$assembly_b]+set}" ]] || die "Pair assembly not selected: $assembly_b"
        [ "$assembly_a" != "$assembly_b" ] || die "Self-pair is not allowed: $assembly_a"
        if [[ "$assembly_a" < "$assembly_b" ]]; then printf '%s\t%s\n' "$assembly_a" "$assembly_b"; else printf '%s\t%s\n' "$assembly_b" "$assembly_a"; fi
    done < "$PAIRS_FILE" | LC_ALL=C sort -u > "$PAIR_LIST"
else
    : > "$PAIR_LIST"
    for ((i = 0; i < ${#ASSEMBLIES[@]}; i++)); do
        for ((j = i + 1; j < ${#ASSEMBLIES[@]}; j++)); do
            printf '%s\t%s\n' "${ASSEMBLIES[$i]}" "${ASSEMBLIES[$j]}" >> "$PAIR_LIST"
        done
    done
fi

PAIR_COUNT=$(wc -l < "$PAIR_LIST" | tr -d ' ')
[ "$PAIR_COUNT" -gt 0 ] || die 'No valid assembly pairs selected.'
log "Preparing $PAIR_COUNT MCScanX pair directories"

while IFS=$'\t' read -r assembly_a assembly_b; do
    pair="${assembly_a}__vs__${assembly_b}"
    pair_dir="$OUTPUT_DIR/pairwise_mcscanx/$pair"
    if [ "$FORCE" -eq 1 ]; then rm -rf "$pair_dir"; fi
    mkdir -p "$pair_dir"
    cat "$POSITIONS_DIR/$assembly_a.gff" "$POSITIONS_DIR/$assembly_b.gff" > "$pair_dir/$pair.gff"
    : > "$pair_dir/$pair.blast"
done < "$PAIR_LIST"

log 'Splitting DIAMOND matches into selected pair directories'
awk -F '\t' -v output_dir="$OUTPUT_DIR/pairwise_mcscanx" -v pairs_file="$PAIR_LIST" '
    BEGIN {
        while ((getline < pairs_file) > 0) {
            split($0, pair_parts, "\t")
            selected[pair_parts[1] "__vs__" pair_parts[2]] = 1
        }
        close(pairs_file)
    }
    {
        split($1, query, "[|]"); split($2, subject, "[|]")
        if (query[1] == subject[1]) next
        if (query[1] < subject[1]) pair = query[1] "__vs__" subject[1]
        else pair = subject[1] "__vs__" query[1]
        if (pair in selected) print >> output_dir "/" pair "/" pair ".blast"
    }
' "$CROSS_ASSEMBLY"

complete=0
skipped=0
failed=0
while IFS=$'\t' read -r assembly_a assembly_b; do
    pair="${assembly_a}__vs__${assembly_b}"
    pair_dir="$OUTPUT_DIR/pairwise_mcscanx/$pair"
    blast_file="$pair_dir/$pair.blast"
    collinearity_file="$pair_dir/$pair.collinearity"
    log_file="$pair_dir/mcscanx.log"
    if [ ! -s "$blast_file" ]; then
        log "SKIPPED no DIAMOND matches: $pair"
        skipped=$((skipped + 1))
        continue
    fi
    if [ "$FORCE" -ne 1 ] && [ -s "$collinearity_file" ]; then
        log "SKIPPED already complete: $pair"
        skipped=$((skipped + 1))
        continue
    fi
    log "RUNNING MCScanX: $pair"
    if (cd "$pair_dir" && MCScanX "$pair" -s "$MIN_ANCHORS" -e "$E_VALUE") > "$log_file" 2>&1; then
        [ -s "$collinearity_file" ] || die "MCScanX reported success but no .collinearity file was made: $pair"
        complete=$((complete + 1))
    else
        printf 'FAILED: %s (see %s)\n' "$pair" "$log_file" >&2
        failed=$((failed + 1))
    fi
done < "$PAIR_LIST"

log "Finished: complete=$complete skipped=$skipped failed=$failed"
[ "$failed" -eq 0 ]
