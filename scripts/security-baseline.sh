#!/bin/sh
set -eu

if rg -n --hidden \
  --glob '!.git/**' --glob '!.venv/**' --glob '!scripts/security-baseline.sh' \
  '(-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----|ghp_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,})' .; then
  echo "Potential credential material found" >&2
  exit 1
fi

if rg -n --hidden --glob '!.git/**' --glob '!.venv/**' \
  'image:[[:space:]]+[^#[:space:]]+:latest([[:space:]]|$)' compose.yaml; then
  echo "Unpinned latest container image found" >&2
  exit 1
fi

if rg -n --hidden --glob '!.git/**' --glob '!.venv/**' \
  '0\.0\.0\.0:(5432|6379):' compose.yaml; then
  echo "Database or queue port exposed on all interfaces" >&2
  exit 1
fi

echo "M1 baseline security checks passed"
