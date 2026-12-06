#!/usr/bin/env bash
# Read-only pre-start gate for the private Support staging panel.
set -euo pipefail

if [[ $# != 1 || "$1" != /* || ! -r "$1" ]]; then
  printf '%s\n' 'SUPPORT_STAGING_CA_UNAVAILABLE' >&2
  exit 1
fi

ca="$1"
probe() {
  local code
  code=$(/usr/bin/curl --silent --noproxy '*' --proto '=https,http' \
    --connect-timeout 2 --max-time 2 --output /dev/null --write-out '%{http_code}' "$@") || return 1
  [[ "$code" == 200 ]]
}
for ((attempt=1; attempt<=12; attempt++)); do
  if probe --cacert "$ca" 'https://localhost:18200/v1/sys/health' &&
     probe --cacert "$ca" 'https://localhost:18443/realms/support-staging/.well-known/openid-configuration' &&
     probe 'http://127.0.0.1:18080/health/ready'; then
    printf '%s\n' 'SUPPORT_STAGING_DEPENDENCIES_READY'
    exit 0
  fi
  sleep 2
done
printf '%s\n' 'SUPPORT_STAGING_DEPENDENCIES_UNAVAILABLE' >&2
exit 1
