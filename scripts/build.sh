#!/bin/bash
# Launch from the repository with the workstation prerequisites checked.
# Propagate build gate failures before deploying over SSH.
set -eu
cd "$(dirname "$0")/.."
python3 scripts/bootstrap.py
exec .venv/bin/python agentic-pipelines/scripts/governed_build.py --repo-root . -- .venv/bin/python scripts/deploy.py "$@"
