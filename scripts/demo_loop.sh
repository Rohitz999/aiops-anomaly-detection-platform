#!/usr/bin/env bash
set -euo pipefail

UI="http://localhost:8080"
AM="http://localhost:9093"
CORR="http://localhost:9095"
INSTANCE="demo-$(date +%s)"
ALERT='{"labels":{"alertname":"DiskAlmostFull","instance":"'"$INSTANCE"'","severity":"critical"},"annotations":{"summary":"Automated demo alert"}}'
RESOLVE='{"labels":{"alertname":"DiskAlmostFull","instance":"'"$INSTANCE"'","severity":"critical"},"annotations":{"summary":"Automated demo alert"},"endsAt":"2020-01-01T00:00:00Z"}'

echo "1. Firing synthetic DiskAlmostFull on $INSTANCE"
curl -fsS -X POST "$AM/api/v2/alerts" -H "Content-Type: application/json" -d "[$ALERT]" > /dev/null
echo "   waiting for group_wait (30s) + correlation..."
sleep 36

echo "2. Checking correlation incident"
INC=$(curl -fsS "$CORR/incidents" | python3 -c "
import json,sys
d=json.load(sys.stdin)
m=[i for i in d['incidents'] if i['instance']=='$INSTANCE']
print(json.dumps(m[0], indent=2) if m else 'NONE')
")
echo "$INC"

echo "3. Chat health summary"
curl -fsS -X POST "$UI/api/chat" -H "Content-Type: application/json" \
  -d '{"message":"health summary"}' | python3 -m json.tool

echo "4. Clearing synthetic alert"
curl -fsS -X POST "$AM/api/v2/alerts" -H "Content-Type: application/json" -d "[$RESOLVE]" > /dev/null
echo "   done. Wait 10s for resolve propagation."
sleep 10

echo "5. Clearing resolved incidents"
curl -fsS -X POST "$UI/api/incidents/clear-resolved" | python3 -m json.tool
