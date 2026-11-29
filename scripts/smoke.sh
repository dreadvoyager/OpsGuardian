#!/bin/sh
set -eu

curl --fail --silent --show-error http://localhost:8080/health/live >/dev/null
curl --fail --silent --show-error http://localhost:8080/health/ready >/dev/null
curl --fail --silent --show-error http://localhost:8000/health/ready >/dev/null
curl --fail --silent --show-error \
  -H 'content-type: application/json' \
  -d '{"sku":"demo-widget","unit_price_cents":1000,"quantity":2}' \
  http://localhost:8000/checkout >/dev/null
curl --fail --silent --show-error http://localhost:8000/metrics/ \
  | grep -q 'http_server_requests_total'
curl --fail --silent --show-error http://localhost:9090/-/ready >/dev/null
echo "M1 smoke checks passed"
