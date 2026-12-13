#!/usr/bin/env bash
# Download one SensoDat collection, load it into a local MongoDB container, and
# export a compact cache file for the offline evaluation harness.
#
# Usage:  make sensodat-up        (or: bash scripts/setup_sensodat.sh)
#
# Environment overrides (all optional):
#   SENSODAT_COLLECTION  collection to load        (default: campaign_11_frenetic, the evaluator's default)
#   MONGO_CONTAINER      container name            (default: sdc-mongo)
#   MONGO_PORT           host port for MongoDB     (default: 27017)
#   DATA_DIR             where the .bson is kept   (default: data/sensodat)
#   SKIP_CACHE=1         do not export data/cache/<collection>.json.gz
#
# Why not `git clone` SensoDat? Its Git LFS store holds ~70 collections (tens of
# GB). The official evaluator only reads one, so we download that single LFS
# object over HTTPS and verify its SHA-256 against the LFS pointer.
# The script is idempotent: re-running it skips the steps that are already done.
set -euo pipefail
# Git Bash on Windows rewrites arguments that look like POSIX paths (/tmp/...),
# which breaks paths inside the container. This turns that off; no-op elsewhere.
export MSYS_NO_PATHCONV=1

COLLECTION="${SENSODAT_COLLECTION:-campaign_11_frenetic}"
MONGO_CONTAINER="${MONGO_CONTAINER:-sdc-mongo}"
MONGO_PORT="${MONGO_PORT:-27017}"
DATA_DIR="${DATA_DIR:-data/sensodat}"
CACHE_FILE="data/cache/${COLLECTION}.json.gz"
# Pinned for reproducibility (tag + digest).
MONGO_IMAGE="mongo:7.0.50@sha256:9cd8fe3671ece58fce719a18daf16aab516a971f5f5ba59bed330ae10778c20f"
SENSODAT_REF="${SENSODAT_REF:-main}"
RAW_URL="https://raw.githubusercontent.com/christianbirchler-org/sensodat/${SENSODAT_REF}/mongodump/sensodat"
MEDIA_URL="https://media.githubusercontent.com/media/christianbirchler-org/sensodat/${SENSODAT_REF}/mongodump/sensodat"

step() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }
sha256_of() {
    if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1
    else shasum -a 256 "$1" | cut -d' ' -f1; fi
}

cd "$(dirname "$0")/.."
command -v docker >/dev/null 2>&1 || die "docker is not installed or not on PATH"
command -v curl >/dev/null 2>&1 || die "curl is not installed or not on PATH"
docker info >/dev/null 2>&1 || die "the Docker daemon is not running (start Docker Desktop / dockerd)"

# ---------------------------------------------------------------------------
step "1/4 Download ${COLLECTION}.bson from SensoDat (Git LFS object)"
mkdir -p "${DATA_DIR}"
bson="${DATA_DIR}/${COLLECTION}.bson"
# The file in the Git tree is a small LFS pointer that contains the SHA-256.
pointer="$(curl -fsSL "${RAW_URL}/${COLLECTION}.bson")" \
    || die "collection '${COLLECTION}' not found in SensoDat (${RAW_URL})"
expected_sha="$(printf '%s\n' "${pointer}" | sed -n 's/^oid sha256:\([0-9a-f]*\)$/\1/p')"
expected_size="$(printf '%s\n' "${pointer}" | sed -n 's/^size \([0-9]*\)$/\1/p')"
[[ -n "${expected_sha}" ]] || die "unexpected LFS pointer format for ${COLLECTION}.bson"

if [[ -f "${bson}" && "$(sha256_of "${bson}")" == "${expected_sha}" ]]; then
    echo "Already downloaded and verified: ${bson}"
else
    echo "Downloading $((expected_size / 1024 / 1024)) MB to ${bson} ..."
    curl -fL --progress-bar "${MEDIA_URL}/${COLLECTION}.bson" -o "${bson}.part"
    [[ "$(sha256_of "${bson}.part")" == "${expected_sha}" ]] \
        || die "SHA-256 mismatch for ${bson}.part (corrupted download?); delete it and retry"
    mv "${bson}.part" "${bson}"
    echo "Verified SHA-256 ${expected_sha:0:16}..."
fi

# ---------------------------------------------------------------------------
step "2/4 Start MongoDB container '${MONGO_CONTAINER}' on port ${MONGO_PORT}"
if [[ "$(docker ps --filter "name=^${MONGO_CONTAINER}\$" --format '{{.Names}}')" == "${MONGO_CONTAINER}" ]]; then
    echo "Already running."
elif [[ "$(docker ps -a --filter "name=^${MONGO_CONTAINER}\$" --format '{{.Names}}')" == "${MONGO_CONTAINER}" ]]; then
    docker start "${MONGO_CONTAINER}" >/dev/null
    echo "Restarted the existing container."
else
    # A named volume keeps the data when the container is removed and recreated.
    docker run -d --name "${MONGO_CONTAINER}" -p "${MONGO_PORT}:27017" \
        -v sdc-mongo-data:/data/db "${MONGO_IMAGE}" >/dev/null
    echo "Started ${MONGO_IMAGE%@*}."
fi
printf 'Waiting for MongoDB to accept connections'
for _ in $(seq 1 60); do
    if docker exec "${MONGO_CONTAINER}" mongosh --quiet --eval 'db.runCommand({ping: 1}).ok' >/dev/null 2>&1; then
        echo " ready."
        break
    fi
    printf '.'
    sleep 1
done
docker exec "${MONGO_CONTAINER}" mongosh --quiet --eval 'db.runCommand({ping: 1}).ok' >/dev/null 2>&1 \
    || die "MongoDB did not become ready; check 'docker logs ${MONGO_CONTAINER}'"

# ---------------------------------------------------------------------------
step "3/4 Restore sensodat.${COLLECTION}"
count="$(docker exec "${MONGO_CONTAINER}" mongosh --quiet sensodat \
    --eval "db.getCollection('${COLLECTION}').countDocuments()")"
if [[ "${count}" -gt 0 ]]; then
    echo "Already loaded (${count} documents)."
else
    docker cp "${bson}" "${MONGO_CONTAINER}:/tmp/${COLLECTION}.bson"
    docker exec "${MONGO_CONTAINER}" mongorestore --quiet --drop \
        --db sensodat --collection "${COLLECTION}" "/tmp/${COLLECTION}.bson"
    docker exec "${MONGO_CONTAINER}" rm -f "/tmp/${COLLECTION}.bson"
    count="$(docker exec "${MONGO_CONTAINER}" mongosh --quiet sensodat \
        --eval "db.getCollection('${COLLECTION}').countDocuments()")"
    echo "Loaded ${count} documents."
fi

# ---------------------------------------------------------------------------
step "4/4 Export the evaluation cache ${CACHE_FILE}"
if [[ "${SKIP_CACHE:-0}" == "1" ]]; then
    echo "Skipped (SKIP_CACHE=1)."
else
    uv run python -m evaluation.dataset export \
        --mongo-uri "mongodb://localhost:${MONGO_PORT}" \
        --collection "${COLLECTION}" \
        --out "${CACHE_FILE}"
fi

printf '\nDone. MongoDB: mongodb://localhost:%s  database: sensodat  collection: %s\n' "${MONGO_PORT}" "${COLLECTION}"
printf 'Stop it with: docker stop %s   (data is kept in the sdc-mongo-data volume)\n' "${MONGO_CONTAINER}"
