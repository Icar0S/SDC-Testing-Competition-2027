#!/usr/bin/env bash
# Vendor the official gRPC interface from the competition repository.
#
# Usage:
#   bash scripts/sync_proto.sh           # download upstream and (re)write proto/interface_2027.proto
#   bash scripts/sync_proto.sh --check   # exit 1 if our copy differs from upstream (no files written)
#
# Why vendor instead of downloading during the Docker build? The evaluation VM
# has no internet access, and a pinned copy makes every build reproducible.
# The upstream content is kept byte-for-byte below a short provenance header.
set -euo pipefail

UPSTREAM_REPO="https://github.com/christianbirchler-org/sdc-testing-competition"
UPSTREAM_REF="${UPSTREAM_REF:-main}"
UPSTREAM_PATH="tools/minimizers/interface_2027.proto"
TARGET="proto/interface_2027.proto"
MARKER="// ---- upstream content starts below this line ----"

cd "$(dirname "$0")/.."

commit="$(git ls-remote "${UPSTREAM_REPO}.git" "refs/heads/${UPSTREAM_REF}" | cut -f1)"
if [[ -z "${commit}" ]]; then
    echo "error: could not resolve ${UPSTREAM_REF} in ${UPSTREAM_REPO}" >&2
    exit 2
fi
raw_url="https://raw.githubusercontent.com/christianbirchler-org/sdc-testing-competition/${commit}/${UPSTREAM_PATH}"
upstream="$(mktemp)"
trap 'rm -f "${upstream}"' EXIT
curl --fail --silent --show-error --location "${raw_url}" --output "${upstream}"

if [[ "${1:-}" == "--check" ]]; then
    # Compare only the part below the marker, i.e. the upstream bytes.
    if [[ ! -f "${TARGET}" ]]; then
        echo "error: ${TARGET} does not exist; run without --check first" >&2
        exit 2
    fi
    if sed -n "/^${MARKER//\//\\/}\$/,\$p" "${TARGET}" | tail -n +2 | cmp -s - "${upstream}"; then
        echo "OK: ${TARGET} matches upstream ${UPSTREAM_REF} (${commit:0:12})."
        exit 0
    fi
    echo "DIFFERENT: ${TARGET} no longer matches upstream ${UPSTREAM_REF} (${commit:0:12})." >&2
    echo "Run 'bash scripts/sync_proto.sh' then 'make proto', and note the change in docs/competition-rules.md." >&2
    exit 1
fi

mkdir -p "$(dirname "${TARGET}")"
{
    echo "// Vendored copy of the official SDC Testing Competition 2027 gRPC interface."
    echo "// Source:   ${UPSTREAM_REPO}/blob/${commit}/${UPSTREAM_PATH}"
    echo "// Fetched:  $(date -u +%Y-%m-%d) (upstream branch '${UPSTREAM_REF}', commit ${commit})"
    echo "// License:  GPL-3.0, the license of the upstream repository."
    echo "//"
    echo "// DO NOT EDIT. The content below the marker is byte-for-byte identical to upstream;"
    echo "// the evaluator's stubs were generated from the same file, so field names must match."
    echo "// Refresh: bash scripts/sync_proto.sh && make proto"
    echo "// Check:   bash scripts/sync_proto.sh --check"
    echo "${MARKER}"
    cat "${upstream}"
} > "${TARGET}"
echo "Wrote ${TARGET} from ${UPSTREAM_REF} (${commit:0:12})."
