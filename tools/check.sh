#!/usr/bin/env bash
# The checks to run before every push (and what the "Checks" workflow runs on each pull request).
# Needs only Python 3.12+ and `pip install requests`; ffmpeg is optional (one test skips without it).
set -euo pipefail
cd "$(dirname "$0")/.."
python -m py_compile *.py tools/*.py tests/*.py
python -m unittest discover -s tests -v
