#!/usr/bin/env bash
# Edit the five variables below, then submit with:
#   sbatch submit_mcscanx_pipeline.slurm
#
# This requests one compute node because DIAMOND uses shared memory and the
# pipeline runs the pairwise MCScanX stage sequentially for reliable resuming.

#SBATCH --job-name=amaranthus_mcscanx
#SBATCH --cpus-per-task=32
#SBATCH --mem=128G
#SBATCH --time=3-00:00:00
#SBATCH --output=mcscanx_%j.out
#SBATCH --error=mcscanx_%j.err

set -euo pipefail

PROJECT_DIR="/home/kaur23/Documents/Raman/AmaranthusGDB/AmaranthDB/orthology"
THREADS="${SLURM_CPUS_PER_TASK:-32}"

# Replace these with the module/conda commands on the cluster.
module load diamond || true
module load mcscanx || true

bash "$PROJECT_DIR/run_mcscanx_pipeline.sh" \
    --root "$PROJECT_DIR" \
    --threads "$THREADS"
