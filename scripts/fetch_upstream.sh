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

# The upstream repository keeps data files in Git LFS, and we need none of them.
# Run git with the LFS filters and all hooks switched off, so the fetch works
# whether or not git-lfs is installed, even in a clone where git-lfs once left
# its hooks (they fail with "git-lfs was not found on your path").
git_upstream() {
    git -c filter.lfs.smudge= -c filter.lfs.clean= -c filter.lfs.process= \
        -c filter.lfs.required=false -c core.hooksPath=/dev/null "$@"
}

if [[ -d "${DEST}/.git" ]]; then
    git_upstream -C "${DEST}" fetch --quiet --depth 1 origin "${UPSTREAM_REF}"
    git_upstream -C "${DEST}" checkout --quiet --detach FETCH_HEAD
else
    mkdir -p "$(dirname "${DEST}")"
    # autocrlf=false keeps upstream's LF line endings on Windows, so the
    # evaluator image is built from byte-identical files on every OS.
    git_upstream -c core.autocrlf=false clone --quiet --depth 1 --branch "${UPSTREAM_REF}" \
        "${UPSTREAM_REPO}" "${DEST}"
    git -C "${DEST}" config core.autocrlf false
fi
echo "Upstream ${UPSTREAM_REF} at $(git -C "${DEST}" log -1 --format='%h (%cs) %s') in ${DEST}"
