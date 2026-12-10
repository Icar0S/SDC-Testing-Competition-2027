"""Generate the gRPC Python stubs from proto/interface_2027.proto.

Run it with ``make proto`` (or ``uv run python scripts/generate_proto.py``).

The stubs are committed to the repository (see docs/architecture.md, "Generated
stubs") so the Docker image does not need grpcio-tools. CI runs this script and
fails if the output differs from what is committed.
"""

from __future__ import annotations

import os
import sys
from importlib.resources import files
from pathlib import Path

from grpc_tools import protoc

ROOT = Path(__file__).resolve().parent.parent
PROTO_FILE = "proto/interface_2027.proto"
OUTPUT_ROOT = "tool/src"
# protoc's "-I<virtual>=<physical>" syntax maps the vendored file into our
# package path. The generated *_pb2_grpc.py then imports
# `from sdc_minimizer.generated import interface_2027_pb2` instead of a bare
# top-level `import interface_2027_pb2`, which only works when the stubs sit
# next to the script that imports them.
VIRTUAL_PACKAGE_DIR = "sdc_minimizer/generated"
GENERATED_FILES = (
    "interface_2027_pb2.py",
    "interface_2027_pb2.pyi",
    "interface_2027_pb2_grpc.py",
)


def main() -> int:
    """Run protoc and normalise the output; return the process exit code."""
    os.chdir(ROOT)
    well_known_protos = files("grpc_tools") / "_proto"
    args = [
        "grpc_tools.protoc",
        f"-I{VIRTUAL_PACKAGE_DIR}=proto",
        f"-I{well_known_protos}",
        f"--python_out={OUTPUT_ROOT}",
        f"--pyi_out={OUTPUT_ROOT}",
        f"--grpc_python_out={OUTPUT_ROOT}",
        PROTO_FILE,
    ]
    exit_code = protoc.main(args)
    if exit_code != 0:
        print(f"protoc failed with exit code {exit_code}", file=sys.stderr)
        return exit_code

    out_dir = Path(OUTPUT_ROOT) / VIRTUAL_PACKAGE_DIR
    for name in GENERATED_FILES:
        path = out_dir / name
        # Force LF line endings so the output is byte-identical on every OS.
        path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n"))
        print(f"generated {path.as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
