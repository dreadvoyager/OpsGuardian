#!/bin/sh
set -eu

if ! command -v rg >/dev/null 2>&1; then
  echo "ripgrep (rg) is required for the baseline security checks" >&2
  exit 2
fi

scan_matches() {
  if rg "$@"; then
    return 0
  else
    scan_status=$?
    if [ "$scan_status" -eq 1 ]; then
      return 1
    fi
    echo "Baseline security scan failed (ripgrep exit $scan_status)" >&2
    exit "$scan_status"
  fi
}

if scan_matches --files-with-matches --hidden \
  --glob '!.git/**' --glob '!.venv/**' --glob '!scripts/security-baseline.sh' \
  '(-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----|ghp_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,})' .; then
  echo "Potential credential material found" >&2
  exit 1
fi

if scan_matches -n --hidden --glob '!.git/**' --glob '!.venv/**' \
  'image:[[:space:]]+[^#[:space:]]+:latest([[:space:]]|$)' compose.yaml; then
  echo "Unpinned latest container image found" >&2
  exit 1
fi

if scan_matches -n --hidden --glob '!.git/**' --glob '!.venv/**' \
  '0\.0\.0\.0:(5432|6379):' compose.yaml; then
  echo "Database or queue port exposed on all interfaces" >&2
  exit 1
fi

for protected_path in .env .git .venv; do
  if ! scan_matches --fixed-strings --line-regexp "$protected_path" .dockerignore >/dev/null; then
    echo "Docker build context does not exclude $protected_path" >&2
    exit 1
  fi
done

echo "M1 baseline security checks passed"
