#!/usr/bin/env bash
set -euo pipefail

# demo.sh
# Installs requirements and runs the testsuite for Montreal with 4 plows and scenario p1

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
REQ="${ROOT_DIR}/requirements.txt"
OUT_DIR="${ROOT_DIR}/results/demo"
GRAPH="${ROOT_DIR}/data/montreal_complete.graphml"

#echo "Installing Python requirements..."
#python3 -m pip install --user -r "$REQ"

mkdir -p "$OUT_DIR"

echo "Running testsuite: Montreal, 4 plows, scenario p1"
python3 test_suite.py \
    --graph "$GRAPH" \
    --areas montreal \
    --plows 4 \
    --scenarios p1 \
    --show-paths \
    --plot \
    --out-dir "$OUT_DIR"

echo "Demo finished. Results in: $OUT_DIR"
