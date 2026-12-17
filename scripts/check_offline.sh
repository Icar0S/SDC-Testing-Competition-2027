#!/usr/bin/env bash
# Prove that the image works with networking disabled, as on the evaluation VM.
#
# Usage: make docker-check-offline      (or: bash scripts/check_offline.sh [IMAGE])
#
#   1. Start the server in a container with `--network none` (loopback only).
#   2. Confirm that the container really cannot reach the internet.
#   3. From inside that same container, call Name and Minimize over gRPC.
#   4. Run the in-process self-check (Name, Initialize, Minimize) in a second
#      `--network none` container.
#   5. Confirm that the image carries its license (/app/LICENSE.md).
set -euo pipefail
export MSYS_NO_PATHCONV=1  # keep Git Bash on Windows from rewriting arguments

IMAGE="${1:-curvecut:latest}"
NAME="curvecut-offline-check"

cleanup() { docker rm -f "${NAME}" >/dev/null 2>&1 || true; }
trap cleanup EXIT
cleanup

echo "==> Starting ${IMAGE} with --network none"
docker run -d --name "${NAME}" --network none "${IMAGE}" >/dev/null

echo "==> The container has no internet access:"
docker exec "${NAME}" python -c '
import socket
try:
    socket.create_connection(("1.1.1.1", 443), timeout=3)
except OSError as error:
    print(f"    outbound connection refused as expected ({error.__class__.__name__})")
else:
    raise SystemExit("    ERROR: the container could reach the internet")
'

echo "==> gRPC calls from inside the container to the running server:"
docker exec "${NAME}" python -m sdc_minimizer selfcheck --target localhost:50051

echo "==> In-process self-check in a fresh --network none container:"
docker run --rm --network none "${IMAGE}" selfcheck

echo "==> The image carries its license:"
docker exec "${NAME}" test -s /app/LICENSE.md \
    || { echo "    ERROR: /app/LICENSE.md is missing from the image"; exit 1; }
echo "    /app/LICENSE.md is present"

echo "==> Server log:"
docker logs "${NAME}" 2>&1 | sed 's/^/    /'
echo "Offline check passed."
