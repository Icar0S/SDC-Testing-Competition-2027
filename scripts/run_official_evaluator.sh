#!/usr/bin/env bash
# Build the official evaluator from the competition repository and run it
# against our running tool, exactly as the organizers' README describes.
#
# Prerequisites (each in its own terminal, or detached):
#   make sensodat-up      # MongoDB with SensoDat on localhost:27017
#   make docker-run       # our tool on localhost:50051
#
# Usage: make eval-official      (or: bash scripts/run_official_evaluator.sh)
#        make official-name      (or: bash scripts/run_official_evaluator.sh name)
#                                 only checks the connection: no MongoDB needed
#
# Environment overrides:
#   TOOL_URI          where the evaluator finds our tool (default: localhost:50051)
#   SENSODAT_URI      MongoDB URI for the evaluator     (default: mongodb://localhost:27017)
#   SKIP_INITIALIZE=1 call `minimize` without `initialize` first
#   EVALUATOR_IMAGE   tag for the evaluator image       (default: sdc-official-evaluator)
#   UPSTREAM_REF      upstream branch to build          (default: main)
#
# The evaluator container uses --net=host, as in the official instructions, so
# "localhost" means the Docker host (on Docker Desktop: the Docker VM, where
# ports published with -p are also reachable).
set -euo pipefail
export MSYS_NO_PATHCONV=1  # keep Git Bash on Windows from rewriting arguments

TOOL_URI="${TOOL_URI:-localhost:50051}"
SENSODAT_URI="${SENSODAT_URI:-mongodb://localhost:27017}"
EVALUATOR_IMAGE="${EVALUATOR_IMAGE:-sdc-official-evaluator}"
EVALUATOR_DIR=".cache/upstream/sdc-testing-competition/tools/minimizers/tool_evaluator"
LOG="results/official_evaluation.txt"

step() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
evaluator() {
    docker run --rm --net=host -e PYTHONUNBUFFERED=1 "${EVALUATOR_IMAGE}" --tool-uri "${TOOL_URI}" "$@"
}

cd "$(dirname "$0")/.."

step "1/5 Fetch the competition repository"
bash scripts/fetch_upstream.sh

step "2/5 Build the official evaluator image (${EVALUATOR_IMAGE})"
docker build --quiet -t "${EVALUATOR_IMAGE}" "${EVALUATOR_DIR}"

step "3/5 evaluator name"
evaluator name
if [[ "${1:-}" == "name" ]]; then
    exit 0
fi

if [[ "${SKIP_INITIALIZE:-0}" == "1" ]]; then
    step "4/5 evaluator initialize (skipped: SKIP_INITIALIZE=1)"
else
    step "4/5 evaluator initialize --sensodat-uri ${SENSODAT_URI}"
    start=$(date +%s)
    evaluator initialize --sensodat-uri "${SENSODAT_URI}"
    echo "(initialize took $(( $(date +%s) - start )) s wall time)"
fi

step "5/5 evaluator minimize --evaluation  (output saved to ${LOG})"
mkdir -p results
start=$(date +%s)
evaluator minimize --sensodat-uri "${SENSODAT_URI}" --evaluation | tee "${LOG}"
elapsed=$(( $(date +%s) - start ))
echo "(minimize took ${elapsed} s wall time)"

step "Summary of the official output with our metrics"
uv run python -m evaluation.official_report "${LOG}" --minimize-seconds "${elapsed}" \
    --csv results/official_evaluation.csv
