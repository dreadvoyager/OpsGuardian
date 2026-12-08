#!/bin/sh
set -eu

project=${OPSGUARDIAN_DEMO_PROJECT:-}
if [ -z "$project" ] && [ -f .local/demo-project ]; then
  project=$(cat .local/demo-project)
fi

demo() {
  docker compose -p "${project:-opsguardian}" \
    -f compose.yaml -f compose.incidents.yaml -f compose.logs.yaml -f compose.recovery.yaml \
    --profile fault "$@"
}

if [ "${1:-}" = history ]; then
  demo exec -T postgres psql -v ON_ERROR_STOP=1 -U opsguardian -d opsguardian \
    < scripts/seed-local-history.sql
  exit
fi

case "${1:-}" in
  replay)
    demo exec -T api python -m apps.api.app.replay_investigations
    exit
    ;;
  replay-apply)
    demo exec -T api python -m apps.api.app.replay_investigations --apply
    exit
    ;;
esac

umask 077
mkdir -p -m 700 .local
mkdir -p .local/verification
chmod 0755 .local/verification
for role in alert-webhook dashboard recovery-approver recovery-controller; do
  token_file=".local/$role-token"
  if [ ! -f "$token_file" ]; then
    openssl rand -hex -out "$token_file" 32
  fi
  chmod 0444 "$token_file"
done

demo up --build --wait --no-recreate
demo exec -T api alembic upgrade head
demo exec -T postgres psql -v ON_ERROR_STOP=1 -U opsguardian -d opsguardian \
  < scripts/seed-local-incidents.sql
printf '\nDashboard: http://%s/dashboard/\n' "$(demo port api 8080)"
