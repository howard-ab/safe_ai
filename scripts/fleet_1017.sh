#!/usr/bin/env bash
# Preflight and optional launch using an existing authorized model-only Fleet recipe.
set -euo pipefail

mode="${1:-preflight}"
if [[ "$mode" != preflight && "$mode" != launch ]]; then
  printf 'Usage: %s [preflight|launch]\n' "$0" >&2
  exit 2
fi

: "${FLEET_DIR:?Set the path to your installed Fleet checkout}"
: "${FLEET_ALLOCATION:?Set your authorized GPU allocation name}"
: "${FLEET_RUNTIME_DIR:?Set an absolute path to local runtime output}"
cfg="${FLEET_CONFIG:-examples/harbor_new/configs/exp_deepseek_1017_serve.yaml}"
uv="${FLEET_UV:-uv}"
priority="${FLEET_PRIORITY:-medium}"

if [[ "$FLEET_RUNTIME_DIR" != /* ]]; then
  echo "FLEET_RUNTIME_DIR must be an absolute path" >&2
  exit 2
fi
if [[ -n "${FLEET_SDK_BIN:-}" ]]; then
  export PATH="$FLEET_SDK_BIN:$PATH"
fi
cd "$FLEET_DIR"
test -f "$cfg" || { echo "Fleet configuration not found: $cfg" >&2; exit 2; }
umask 077
mkdir -p "$FLEET_RUNTIME_DIR"

overrides=(
  -o "+system.output_dir=$FLEET_RUNTIME_DIR"
  -o "+mlsc.create_job.job.allocation_name=$FLEET_ALLOCATION"
  -o "++mlsc.create_job.job.job_priority_class=$priority"
)

# Resolve the local Hydra recipe with a dummy token as in the historical preflight.
MLSC_TOKEN=preflight-not-real "$uv" run fleet "$cfg" --print-config "${overrides[@]}" \
  > "$FLEET_RUNTIME_DIR/resolved.yaml"
printf 'Preflight complete: %s/resolved.yaml\n' "$FLEET_RUNTIME_DIR"

if [[ "$mode" == launch ]]; then
  : "${MLSC_TOKEN:?Set a valid MLSC token in the environment before launch}"
  log="$FLEET_RUNTIME_DIR/fleet-$(date +%Y%m%d-%H%M%S).log"
  # Preserve the runner exit status even when output is passed through tee.
  "$uv" run fleet "$cfg" "${overrides[@]}" 2>&1 | tee "$log"
  printf 'Fleet log: %s\n' "$log"
fi
