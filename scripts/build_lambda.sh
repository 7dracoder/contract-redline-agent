#!/usr/bin/env bash
# Builds build/lambda for Lambda arm64 / Python 3.13 without Docker.
set -euo pipefail
cd "$(dirname "$0")/.."
rm -rf build/lambda && mkdir -p build/lambda
uv pip install --quiet --target build/lambda --python-platform aarch64-manylinux2014 --python-version 3.13 --no-deps .
uv export --no-dev --no-emit-project --no-hashes -o build/requirements.txt >/dev/null
uv pip install --quiet --target build/lambda --python-platform aarch64-manylinux2014 --python-version 3.13 -r build/requirements.txt
find build/lambda -name "__pycache__" -type d -prune -exec rm -rf {} +
du -sh build/lambda
