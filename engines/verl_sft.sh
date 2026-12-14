#!/usr/bin/env bash
# AI4AI veRL entry point; configuration is authored in sft_launch.py.
set -euo pipefail
script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
exec python3 "$script_dir/sft_launch.py" "$@"
