"""Repository invariants that are easy to break by accident."""

import re
import tomllib
from pathlib import Path

from sdc_minimizer import __version__
from sdc_minimizer.config import DEFAULT_STRATEGY, TOOL_NAME

ROOT = Path(__file__).resolve().parent.parent
PROTO = ROOT / "proto" / "interface_2027.proto"
GENERATED = ROOT / "tool" / "src" / "sdc_minimizer" / "generated"
MARKER = "// ---- upstream content starts below this line ----"


def test_tool_directory_has_its_own_identical_license():
    # The competition wants a LICENSE.md next to the submitted tool.
    assert (ROOT / "tool" / "LICENSE.md").read_bytes() == (ROOT / "LICENSE.md").read_bytes()


def test_vendored_proto_records_its_source_and_starts_with_upstream_content():
    text = PROTO.read_text(encoding="utf-8")
    header, body = text.split(MARKER + "\n", 1)
    assert "// Source:" in header and "christianbirchler-org/sdc-testing-competition" in header
    assert body.startswith('syntax = "proto3";')
    for name in ("Name", "Initialize", "Minimize", "roadPoint", "testId", "hasFailed"):
        assert name in body


def test_generated_stubs_import_through_the_package():
    grpc_stub = (GENERATED / "interface_2027_pb2_grpc.py").read_text(encoding="utf-8")
    assert "from sdc_minimizer.generated import interface_2027_pb2" in grpc_stub


def test_runtime_dependencies_are_pinned_and_locked_for_docker():
    project = tomllib.loads((ROOT / "tool" / "pyproject.toml").read_text(encoding="utf-8"))
    lock = (ROOT / "tool" / "requirements.lock").read_text(encoding="utf-8")
    for requirement in project["project"]["dependencies"]:
        name, version = requirement.split("==")
        assert re.search(rf"^{re.escape(name)}=={re.escape(version)}\b", lock, re.MULTILINE), name


def test_server_path_does_not_depend_on_mongodb():
    # pymongo is only for evaluation tooling; it must never ship in the image.
    lock = (ROOT / "tool" / "requirements.lock").read_text(encoding="utf-8")
    assert "pymongo" not in lock
    for module in (ROOT / "tool" / "src").rglob("*.py"):
        assert "pymongo" not in module.read_text(encoding="utf-8"), module


def test_image_makefile_and_docs_agree_on_the_default_strategy():
    # The image's SDC_STRATEGY is what the evaluator gets, and `make docker-run`
    # passes the Makefile's STRATEGY into the image, overriding it.
    dockerfile = (ROOT / "tool" / "Dockerfile").read_text(encoding="utf-8")
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    readme = (ROOT / "tool" / "README.md").read_text(encoding="utf-8")
    # The ENV line, not the comment that shows how to override it.
    assert re.findall(r"^\s+SDC_STRATEGY=(\w+)", dockerfile, re.MULTILINE) == [DEFAULT_STRATEGY]
    assert re.findall(r"^STRATEGY\s*\?=\s*(\w+)", makefile, re.MULTILINE) == [DEFAULT_STRATEGY]
    row = r"^\| `SDC_STRATEGY`\s*\| `(\w+)`"
    assert re.findall(row, readme, re.MULTILINE) == [DEFAULT_STRATEGY]


def test_package_version_matches_tool_pyproject():
    # The publish workflow only accepts the tag v<version in tool/pyproject.toml>,
    # and `--version` prints __version__: both must name the same release.
    project = tomllib.loads((ROOT / "tool" / "pyproject.toml").read_text(encoding="utf-8"))
    assert __version__ == project["project"]["version"]


def test_image_name_is_the_tool_name_in_lower_case():
    # Docker image names must be lower case; the published one and the local one agree.
    image = TOOL_NAME.lower()
    workflow = (ROOT / ".github" / "workflows" / "publish-image.yml").read_text(encoding="utf-8")
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    readme = (ROOT / "tool" / "README.md").read_text(encoding="utf-8")
    assert f'IMAGE=ghcr.io/${{GITHUB_REPOSITORY_OWNER,,}}/{image}"' in workflow
    assert re.findall(r"^IMAGE\s*\?=\s*(\S+)", makefile, re.MULTILINE) == [f"{image}:latest"]
    assert f"docker pull ghcr.io/icar0s/{image}:v{__version__}" in readme


def test_one_license_in_pyproject_image_and_license_file():
    # GPL-3.0, like the competition repository and SensoDat; the image carries the text.
    project = tomllib.loads((ROOT / "tool" / "pyproject.toml").read_text(encoding="utf-8"))
    dockerfile = (ROOT / "tool" / "Dockerfile").read_text(encoding="utf-8")
    text = (ROOT / "LICENSE.md").read_text(encoding="utf-8")
    license_id = project["project"]["license"]
    assert license_id.startswith("GPL-3.0")
    assert re.findall(r'org\.opencontainers\.image\.licenses="([^"]+)"', dockerfile) == [license_id]
    assert re.search(r"^COPY LICENSE\.md ", dockerfile, re.MULTILINE)
    assert "GNU GENERAL PUBLIC LICENSE" in text and "Version 3, 29 June 2007" in text
