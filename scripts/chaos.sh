#!/usr/bin/env bash
# Usage: scripts/chaos.sh off|errors|latency|both
set -euo pipefail
curl -fsS "http://localhost:8000/chaos?mode=${1:?mode: off|errors|latency|both}"; echo
