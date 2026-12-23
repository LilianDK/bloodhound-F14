#!/bin/sh
# Write sbom/bloodhound-f14.cdx.json: the Python packages of the Docker image (CycloneDX).
# Resolves the dependencies like the image does (Python 3.12, linux/amd64), on any computer.
# Needs uv (https://docs.astral.sh/uv/). Run from the project folder:  sh scripts/sbom.sh
set -e
out=sbom/bloodhound-f14.cdx.json
env=$(mktemp -d)
trap 'rm -rf "$env"' EXIT

uv venv --quiet "$env/venv"
site=$("$env/venv/bin/python" -c 'import sysconfig; print(sysconfig.get_path("purelib"))')
uv pip install --quiet --target "$site" --only-binary :all: \
    --python-version 3.12 --python-platform x86_64-manylinux_2_28 \
    --requirements pyproject.toml --extra api --extra ui
uvx --quiet --from "cyclonedx-bom>=7" cyclonedx-py environment "$env/venv" \
    --pyproject pyproject.toml --output-reproducible --output-file "$out"
echo "$out written"
