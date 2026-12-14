#!/usr/bin/env bash
set -euo pipefail
project_root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
command -v npm >/dev/null || { echo 'Install Node.js >=24.9 and npm first.' >&2; exit 1; }
mkdir -p "$project_root/harness-runtime"
cp "$project_root/package.json" "$project_root/package-lock.json" "$project_root/harness-runtime/"
npm ci --prefix "$project_root/harness-runtime" --no-audit --no-fund
node "$project_root/harness-runtime/node_modules/@deepseek-ai/dsh-subprocess-local/scripts/ensure-spawn-helper.mjs"
printf '%s\n' 'Harness installed from package-lock.json. See docs/INSTALL.md.'
