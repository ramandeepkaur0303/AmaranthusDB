#!/usr/bin/env bash
  set -u

  BASE="/home/kaur23/Documents/Raman/AmaranthusGDB/AmaranthDB/orthology/genomes_annotaion"
  OUTPUT="/home/kaur23/Documents/Raman/AmaranthusGDB/AmaranthDB/orthology/mcscanx_positions"

  mkdir -p "$OUTPUT"

  rm -f "$OUTPUT"/*.gff

  for ASSEMBLY_DIR in "$BASE"/*; do
    [ -d "$ASSEMBLY_DIR" ] || continue

    ASSEMBLY=$(basename "$ASSEMBLY_DIR")
  GFF3="$ASSEMBLY_DIR/genes.gff3"
  PROTEINS=$(find "$ASSEMBLY_DIR" -maxdepth 1 -type f -iname '*protein*.fa*' -print -quit)
  ID_FILE=$(mktemp)

  if [ -z "$PROTEINS" ]; then
    printf 'Skipping %s: protein FASTA not found\n' "$ASSEMBLY" >&2
    rm -f "$ID_FILE"
    continue
  fi

  awk '/^>/{sub(/^>/, "", $0); sub(/[[:space:]].*/, "", $0); print}' "$PROTEINS" \
    | LC_ALL=C sort -u > "$ID_FILE"
  FEATURE="mRNA"
  MODE="direct"

      case "$ASSEMBLY" in
        Atuberculatus_Amaranthus_tuberculatus.hap1.v01|Atuberculatus_Amaranthus_tuberculatus.hap2.v01)
          FEATURE="gene"
          ;;
        Ahypochondriacus_Ahypochondriacus_v3|Atricolor_ASM2621246v1)
          MODE="protein_to_mrna"
          ;;
      esac

      awk -F '\t' -v feature="$FEATURE" -v mode="$MODE" -v assembly="$ASSEMBLY" '
        function attribute_value(text, key, n, parts, i, prefix) {
          n = split(text, parts, ";")
          prefix = key "="
          for (i = 1; i <= n; i++) {
            if (index(parts[i], prefix) == 1) {
              return substr(parts[i], length(prefix) + 1)
            }
          }
          return ""
        }

        NR == FNR {
          protein_ids[$1] = 1
          next
        }

        $0 ~ /^#/ {
          next
        }

        mode == "protein_to_mrna" {
          if ($3 == "mRNA") {
            mrna_contig[attribute_value($9, "ID")] = $1
            mrna_start[attribute_value($9, "ID")] = $4
            mrna_end[attribute_value($9, "ID")] = $5
          } else if ($3 == "CDS") {
            protein_id = attribute_value($9, "protein_id")
            parent_id = attribute_value($9, "Parent")
            if (protein_id in protein_ids && !(protein_id in protein_parent)) {
              protein_parent[protein_id] = parent_id
            }
          }
          next
        }

        $3 == feature {
          identifier = attribute_value($9, "ID")
          if (identifier in protein_ids && !(identifier in emitted)) {
            print assembly "|" $1 "\t" identifier "\t" $4 "\t" $5
            emitted[identifier] = 1
          }
        }

        END {
          if (mode == "protein_to_mrna") {
            for (protein_id in protein_parent) {
              parent_id = protein_parent[protein_id]
              if (parent_id in mrna_contig) {
                print assembly "|" mrna_contig[parent_id] "\t" protein_id "\t" mrna_start[parent_id] "\t" mrna_end[parent_id]
              }
            }
          }
        }
      ' "$ID_FILE" "$GFF3" | sort -k1,1V -k3,3n > "$OUTPUT/$ASSEMBLY.gff"

    rm -f "$ID_FILE"

    printf "%s\t%s\t%s\n" \
      "$ASSEMBLY" "$FEATURE" "$(wc -l < "$OUTPUT/$ASSEMBLY.gff" | tr -d ' ')"
  done
