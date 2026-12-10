#!/usr/bin/env bash
# Clone (or update) the official competition repository into .cache/upstream/.
# It provides the official evaluator used by `make eval-official` and
# `make verify-ground-truth`. Nothing from it is copied into our repository.
#
# Usage: bash scripts/fetch_upstream.sh       (UPSTREAM_REF=<branch> to pick a branch)
set -euo pipefail

UPSTREAM_REPO="https://github.com/christianbirchler-org/sdc-testing-competition.git"
UPSTREAM_REF="${UPSTREAM_REF:-main}"
DEST=".cache/upstream/sdc-testing-competition"

cd "$(dirname "$0")/.."
# Skip Git LFS downloads: the repository's LFS data files are not needed here.
export GIT_LFS_SKIP_SMUDGE=1

if [[ -d "${DEST}/.git" ]]; then
    git -C "${DEST}" fetch --quiet --depth 1 origin "${UPSTREAM_REF}"
    git -C "${DEST}" checkout --quiet --detach FETCH_HEAD
else
    mkdir -p "$(dirname "${DEST}")"
    # autocrlf=false keeps upstream's LF line endings on Windows, so the
    # evaluator image is built from byte-identical files on every OS.
    git -c core.autocrlf=false clone --quiet --depth 1 --branch "${UPSTREAM_REF}" "${UPSTREAM_REPO}" "${DEST}"
    git -C "${DEST}" config core.autocrlf false
fi
echo "Upstream ${UPSTREAM_REF} at $(git -C "${DEST}" log -1 --format='%h (%cs) %s') in ${DEST}"
