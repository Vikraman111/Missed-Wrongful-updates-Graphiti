#!/usr/bin/env bash
# Package code, data, pinned FalkorDB binaries and patches into one tar.gz and upload it as the private
# Kaggle dataset vikraman0404/graphiti-invalidation-bundle (create on first run, new version afterwards).
# A single archive keeps executable bits and directory layout intact.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=kaggle/dataset
rm -rf "$OUT" && mkdir -p "$OUT"
STAGE=$(mktemp -d)/proj
mkdir -p "$STAGE"/{harness,data/mab/data,data/longmemeval,external/MemoryAgentBench/utils,external/patches,configs}
cp harness/*.py harness/*.sh "$STAGE/harness/"
cp data/*_pairs.json "$STAGE/data/"
cp data/mab/data/Conflict_Resolution-*.parquet "$STAGE/data/mab/data/"
cp data/longmemeval/longmemeval_oracle.json "$STAGE/data/longmemeval/"
cp external/MemoryAgentBench/utils/templates.py "$STAGE/external/MemoryAgentBench/utils/"
[ -f external/MemoryAgentBench/utils/__init__.py ] && cp external/MemoryAgentBench/utils/__init__.py "$STAGE/external/MemoryAgentBench/utils/"
cp external/patches/*_src.diff "$STAGE/external/patches/"
cp requirements.lock "$STAGE/"
cp configs/Modelfile.* "$STAGE/configs/"
cp -r kaggle/bundle/falkordb "$STAGE/falkordb"
tar -czf "$OUT/bundle.tar.gz" -C "$(dirname "$STAGE")" proj
cat > "$OUT/dataset-metadata.json" <<'EOF'
{"title": "graphiti-invalidation-bundle", "id": "vikraman0404/graphiti-invalidation-bundle", "licenses": [{"name": "other"}]}
EOF
ls -la "$OUT"
if .venv/bin/kaggle datasets status vikraman0404/graphiti-invalidation-bundle >/dev/null 2>&1; then
  .venv/bin/kaggle datasets version -p "$OUT" -m "${1:-update}" --dir-mode skip
else
  .venv/bin/kaggle datasets create -p "$OUT" --dir-mode skip   # private by default
fi
