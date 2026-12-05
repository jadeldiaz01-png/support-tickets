#!/usr/bin/env bash
# This drill is confined to the isolated synthetic backup verified during staging.
set -euo pipefail
umask 077
d=/home/ubuntu/support-staging-private
base=/home/ubuntu/support-staging-releases/4dfb90fc712a79f77fba54512f4418a9e7ced285
stage="$base/ops/private-staging"
test "$(git -C "$base" rev-parse HEAD)" = 4dfb90fc712a79f77fba54512f4418a9e7ced285
test -z "$(git -C "$base" status --porcelain)"
expected=7b6eec974188ca2b0317041f6e4d438a39f484c1b17782efe0dc9f4cf4f5926a
printf '%s  %s\n' "$expected" "$d/synthetic-before-acceptance.pg.dump" | sha256sum --check --status
image=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["postgres"]["ref"])' "$stage/images.linux-amd64.json")
docker image inspect "$image" >/dev/null
work=$(mktemp -d /dev/shm/support-drill.XXXXXX)
id=
cleanup() {
 if test -n "$id" && test "$(docker inspect -f '{{index .Config.Labels "com.jadel.support.scope"}}' "$id" 2>/dev/null || true)" = private-restore-drill; then docker rm -f -v "$id" >/dev/null || true; fi
 rm -f -- "$work/bootstrap"
 rmdir -- "$work"
}
trap cleanup EXIT
openssl rand -hex 32 > "$work/bootstrap"
start=$(date +%s)
id=$(docker run -d --pull=never --network none --restart=no --memory=512m --cpus=1 --pids-limit=100 --security-opt=no-new-privileges --label com.jadel.support.scope=private-restore-drill --mount "type=bind,source=$work/bootstrap,destination=/run/support-restore-password,readonly" -e POSTGRES_USER=support_stage_owner -e POSTGRES_PASSWORD_FILE=/run/support-restore-password "$image" -c listen_addresses='')
test -n "$id"
test "$(docker inspect -f '{{.HostConfig.NetworkMode}}' "$id")" = none
test "$(docker inspect -f '{{len .HostConfig.PortBindings}}' "$id")" = 0
for i in {1..40}; do
 if docker exec "$id" psql -qAt -U support_stage_owner -d postgres -c "SELECT 1" >/dev/null 2>&1; then
   test "$(docker inspect -f '{{.State.Health.Status}}' "$id" 2>/dev/null || true)" != unhealthy && sleep 2 && break
 fi
 sleep 1
done
docker exec -i "$id" psql -q -v ON_ERROR_STOP=1 -U support_stage_owner -d postgres <"$stage/support-db-bootstrap.sql" >/dev/null
docker exec -i "$id" pg_restore -U support_stage_owner --role=support_stage_migrator -d support_stage --exit-on-error --no-owner --no-privileges <"$d/synthetic-before-acceptance.pg.dump"
{ printf 'SET ROLE support_stage_migrator;\n'; cat "$stage/support-api-grants.sql"; } | docker exec -i "$id" psql -q -v ON_ERROR_STOP=1 -U support_stage_owner -d support_stage
docker exec -i "$id" psql -qAt -v ON_ERROR_STOP=1 -U support_stage_owner -d support_stage <<'SQL'
DO $drill$
DECLARE
  a uuid; b uuid; a_ticket uuid;
BEGIN
  IF (SELECT count(*) FROM tenants) <> 2 OR (SELECT count(*) FROM users) <> 3 OR (SELECT count(*) FROM tickets) <> 5
    THEN RAISE EXCEPTION 'RESTORED_COUNTS_MISMATCH'; END IF;
  SELECT id INTO STRICT a FROM tenants WHERE slug='staging-example-0';
  SELECT id INTO STRICT b FROM tenants WHERE slug='staging-example-1';
  SELECT id INTO STRICT a_ticket FROM tickets WHERE tenant_id=a AND idempotency_key='staging-0';
  EXECUTE 'SET LOCAL ROLE support_stage_runtime';
  PERFORM set_config('app.tenant_id',a::text,true);
  IF (SELECT count(*) FROM tickets) <> 2 THEN RAISE EXCEPTION 'RESTORED_TENANT_A_MISMATCH'; END IF;
  PERFORM set_config('app.tenant_id',b::text,true);
  IF (SELECT count(*) FROM tickets) <> 3 OR EXISTS(SELECT 1 FROM tickets WHERE id=a_ticket) THEN RAISE EXCEPTION 'RESTORED_TENANT_ISOLATION_FAILED'; END IF;
  PERFORM set_config('app.tenant_id','',true);
  IF EXISTS(SELECT 1 FROM tickets) THEN RAISE EXCEPTION 'RESTORE_ACCESS_WITHOUT_TENANT'; END IF;
  RESET ROLE;
END
$drill$;
SELECT 'RESTORE_COUNTS_2_TENANTS_3_IDENTITIES_5_TICKETS_AND_RLS_PASS';
SQL
echo "RESTORE_WITH_VERIFICATION_SECONDS=$(( $(date +%s) - start ))"
