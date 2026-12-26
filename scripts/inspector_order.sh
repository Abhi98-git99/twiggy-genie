#!/usr/bin/env bash
# One full order through the MCP Inspector CLI against a running server.
#   bash scripts/inspector_order.sh https://your-app.onrender.com
set -euo pipefail

base="${1:-http://localhost:8000}"
base="${base%/}"
inspector="@modelcontextprotocol/inspector@2.20.0"

token=$(curl -fsS --retry 30 --retry-delay 3 --retry-all-errors \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}' \
  "$base/api/eval/token" | jq -r .token)

mcp() {
  npx -y "$inspector" --cli "$base/mcp" --transport http \
    --header "Authorization: Bearer $token" --format json "$@"
}

# Prints the tool's structured result and fails unless it reports ok.
call() {
  local name="$1" out
  shift
  out=$(mcp --method tools/call --tool-name "$name" "$@" | jq -c .result.structuredContent)
  echo "$name -> $out" >&2
  jq -e .ok <<<"$out" >/dev/null
  echo "$out"
}

mcp --method tools/list | jq -r '.result.tools[].name'
call add_to_cart --tool-arg dish_id=D0001 >/dev/null
preview=$(call preview_order)
id=$(jq -r .confirmation_id <<<"$preview")
placed=$(call place_order --tool-arg "confirmation_id=$id")
order=$(jq -r .order.order_id <<<"$placed")
call track_order --tool-arg "order_id=$order" >/dev/null
call cancel_order --tool-arg "order_id=$order" >/dev/null
echo "Inspector order passed: order $order placed, tracked and cancelled."
