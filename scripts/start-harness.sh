#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
if [[ -x "$ROOT/runtime/tools/node/bin/node" ]]; then
  export PATH="$ROOT/runtime/tools/node/bin:$PATH"
fi
export DSH_HOME="$ROOT/harness-home"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
cd "$ROOT"
exec "$ROOT/harness-runtime/node_modules/.bin/dsh" web --no-open --host 127.0.0.1 --port "${HARNESS_PORT:-3080}"
