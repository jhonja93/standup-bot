#!/usr/bin/env bash
# Install from a clone (without pipx). Same as `standup-bot install`.
set -euo pipefail
exec python3 "$(dirname "$0")/standup.py" install
