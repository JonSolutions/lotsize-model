#!/usr/bin/env bash
# Oracle fix: installs the corrected model.py over the buggy one and
# leaves /app/lotplan in a state that must score reward 1.
set -euo pipefail
cp "$(dirname "$0")/reference_model.py" /app/lotplan/model.py
echo "reference fix applied to /app/lotplan/model.py"
