#!/usr/bin/env bash
set -euo pipefail

# borough_study.sh
# Installs requirements and runs the testsuite over all boroughs (1..15 plows, scenarios p1,p2,p3).
# Then runs per-borough single-plow runs to export CSV paths and GIFs and extracts "potman" (chinese_postman) paths.

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
REQ="${ROOT_DIR}/requirements.txt"
GRAPH="${ROOT_DIR}/data/montreal_complete.graphml"
OUT_BASE="${ROOT_DIR}/results/borough_study"
PLOTS_DIR="$OUT_BASE/plots"

BOROUGHS=(outremont verdun anjou rdp_pat)

#echo "Installing Python requirements..."
#python3 -m pip install --user -r "$REQ"

mkdir -p "$OUT_BASE"
mkdir -p "$PLOTS_DIR"

# 1) Full sweep: all boroughs, k=1..15, scenarios p1,p2,p3
echo "Running full sweep (areas=all, plows 1-15, scenarios p1,p2,p3)"
python3 test_suite.py \
    --graph "$GRAPH" \
    --areas all \
    --plows 1-15 \
    --scenarios p1 p2 p3 \
    --plot \
    --out-dir "${OUT_BASE}/all_runs"

# Move generated comparison plots (if any) to results folder
SRC_PLOT_DIR="${ROOT_DIR}/cost_analysis"
if [ -d "$SRC_PLOT_DIR" ]; then
    echo "Collecting plots from ${SRC_PLOT_DIR} → ${PLOTS_DIR}"
    mkdir -p "$PLOTS_DIR"
    find "$SRC_PLOT_DIR" -maxdepth 1 -type f -name "*.png" -exec cp -v {} "$PLOTS_DIR/" \; || true
fi

# 2) Per-borough single-plow run to export paths and GIFs (includes chinese_postman)
for b in "${BOROUGHS[@]}"; do
    OUT_DIR_B="$OUT_BASE/$b"
    mkdir -p "$OUT_DIR_B"
    echo "Running single-plow exports for borough=$b"
    python3 test_suite.py \
        --graph "$GRAPH" \
        --areas "$b" \
        --plows 1 \
        --scenarios p1 p2 p3 \
        --show-paths \
        --export-paths \
        --export-gif \
        --out-dir "$OUT_DIR_B"

    # Extract chinese_postman entries from CSV (if present)
    CSV="$OUT_DIR_B/all_paths_export.csv"
    if [ -f "$CSV" ]; then
        echo "Filtering chinese_postman rows into $OUT_DIR_B/potman_paths.csv"
        # Keep header and rows where algorithm column == chinese_postman
        awk -F',' 'NR==1 || $3=="chinese_postman" {print}' "$CSV" > "$OUT_DIR_B/potman_paths.csv" || true
    fi
done

echo "Borough study completed. Results in: ${OUT_BASE}"
