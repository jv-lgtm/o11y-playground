#!/usr/bin/env bash
# Creates a read-only (Viewer) Grafana service account + token for mcp-grafana
# and writes it to .env (gitignored). The token value is never printed.
set -euo pipefail
cd "$(dirname "$0")/.."
# Optional admin login from .env (GRAFANA_USER / GRAFANA_PASSWORD); other .env lines are kept.
KEEP=""
if [ -f .env ]; then
  KEEP=$(grep -E '^GRAFANA_(USER|PASSWORD)=' .env || true)
  GRAFANA_USER=$(grep -E '^GRAFANA_USER=' .env | head -1 | cut -d= -f2- || true)
  GRAFANA_PASSWORD=$(grep -E '^GRAFANA_PASSWORD=' .env | head -1 | cut -d= -f2- || true)
fi
G=${GRAFANA_URL:-http://localhost:3000}
AUTH=${GRAFANA_ADMIN:-${GRAFANA_USER:-admin}:${GRAFANA_PASSWORD:-admin}}
SA=$(curl -fsS -u "$AUTH" -H 'Content-Type: application/json' \
  -d '{"name":"mcp-sre-agent","role":"Viewer"}' "$G/api/serviceaccounts" \
  || curl -fsS -u "$AUTH" "$G/api/serviceaccounts/search?query=mcp-sre-agent")
ID=$(python3 -c 'import sys,json; d=json.load(sys.stdin); print(d["id"] if "id" in d else d["serviceAccounts"][0]["id"])' <<<"$SA")
TOK=$(curl -fsS -u "$AUTH" -H 'Content-Type: application/json' \
  -d "{\"name\":\"mcp-$(date +%s)\"}" "$G/api/serviceaccounts/$ID/tokens" \
  | python3 -c 'import sys,json; print(json.load(sys.stdin)["key"])')
umask 077
{ printf 'GRAFANA_SERVICE_ACCOUNT_TOKEN=%s\n' "$TOK"; [ -z "$KEEP" ] || printf '%s\n' "$KEEP"; } > .env
echo "Wrote .env (Viewer token). Now: docker compose --profile mcp up -d mcp-grafana"
