#!/usr/bin/env bash
# What a visitor may and may not do at the entry (caddy/Caddyfile), asked of the running stack.
#   ci/check-entry.sh      from a checkout whose stack is up (after bin/demo rebuild)
# It shows the maintenance page to real visitors for a few seconds: on the live host, run it knowingly.
set -euo pipefail
cd "$(dirname "$0")/.."
set -a
# shellcheck source=/dev/null
. ./.env
set +a
scheme=${DEMO_SCHEME:-https}
web=$scheme://$DEMO_WEB_HOST admin=$scheme://$DEMO_ADMIN_HOST public_web=https://$DEMO_WEB_HOST
json='Content-Type: application/json' failed=0

# a visitor: a container on the edge network, the one the published ports lead to. It always connects to caddy,
# whatever the two names resolve to.
visitor() {
  docker run --rm -i --network "${COMPOSE_PROJECT_NAME:-archforge-demo}_edge" curlimages/curl:8.11.1 -sk -m 20 --connect-to ::caddy: "$@"
}
status() { visitor -o /dev/null -w '%{http_code}' "$@"; }
# a write the way the browser sends one (admin console origin for admin routes, so CORS does not pre-empt the gate)
write() { status -X "$1" -H "$json" -H "Origin: $public_web" -d '{}' "$2"; }
admin_write() { status -X "$1" -H "$json" -H "Origin: $admin" -d '{}' "$2"; }
expect() { # expect <what> <expected> <actual>
  if [ "$2" = "$3" ]; then echo "ok    $1"; else echo "FAIL  $1 (expected $2, got $3)"; failed=1; fi
}

expect "the C-end site answers" 200 "$(status "$web/zh")"
expect "the admin console answers" 200 "$(status "$admin/")"
if [ "$scheme" = https ]; then
  expect "plain http is sent to https" 308 "$(status "http://$DEMO_WEB_HOST/zh")"
fi
expect "pages ask not to be indexed" 1 "$(visitor -o /dev/null -D - "$web/zh" | grep -ci '^x-robots-tag: noindex, nofollow')"

# C-end: only four writes are open
expect "signing in reaches the application" 401 \
  "$(status -H "$json" -H "Origin: $public_web" -d '{"username":"nobody","password":"x"}' "$web/api/auth/login")"
expect "submitting an article reaches the application" 401 "$(write POST "$web/api/proxy/web/articles")"
expect "changing an own article reaches the application" 401 "$(write PUT "$web/api/proxy/web/user/articles/1")"
expect "deleting an own article reaches the application" 401 "$(write DELETE "$web/api/proxy/web/user/articles/1")"
for path in /api/auth/register /api/proxy/web/verification-code/send /api/proxy/web/forgot-password \
  /api/proxy/web/reset-password /api/proxy/web/user/change-password /api/proxy/web/file/upload \
  /api/proxy/web/an-endpoint-added-later; do
  expect "POST $path is refused" 403 "$(write POST "$web$path")"
done
expect "PUT on anything else is refused" 403 "$(write PUT "$web/api/proxy/web/user/profile")"
expect "a refusal says why" '{"code":403,"message":"演示环境不开放这个操作"}' \
  "$(visitor -X POST "$web/api/proxy/web/user/change-password")"

# admin console: permissions decide, except for the uploads
expect "the admin API reaches the application" 401 "$(status -X POST -H "$json" -d '{}' "$admin/api/admin/task")"
expect "the file manager's upload is refused" 403 "$(status -X POST "$admin/api/admin/file/upload")"
expect "the article editor's upload is refused" 403 "$(status -X POST "$admin/api/admin/cms/file/upload")"
expect "changing a shared admin password is refused" 403 "$(status -X POST "$admin/api/admin/user/change-password")"
for path in setup confirm disable recovery-codes; do
  expect "changing shared TOTP settings ($path) is refused" 403 "$(status -X POST "$admin/api/admin/user/totp/$path")"
done
expect "administrator TOTP recovery is refused" 403 "$(status -X POST "$admin/api/admin/user/1/reset-totp")"
for path in /api/admin/meta-table/other/data/create /api/admin/meta-table/demo_inventory/schema-preview \
  /api/admin/meta-table/designer/list /api/admin/meta-table/demo_inventory/import; do
  expect "metadata design or other table ($path) is refused" 403 "$(admin_write POST "$admin$path")"
done
expect "inventory create reaches the authenticated backend" 401 \
  "$(admin_write POST "$admin/api/admin/meta-table/demo_inventory/data/create")"
expect "inventory update reaches the authenticated backend" 401 \
  "$(admin_write PUT "$admin/api/admin/meta-table/demo_inventory/data/1")"
expect "inventory delete reaches the authenticated backend" 401 \
  "$(admin_write POST "$admin/api/admin/meta-table/demo_inventory/data/1/delete")"
python3 ci/check-meta.py

expect "a 2 MB request is refused" 413 "$(head -c 2000000 /dev/zero | tr '\0' a \
  | status -H "$json" -H "Origin: $public_web" --data-binary @- "$web/api/auth/login")"

# the maintenance page: for visitors, for every method, and not for the rebuild's own checks
mkdir -p state/flags
touch state/flags/maintenance
trap 'rm -f state/flags/maintenance' EXIT
expect "maintenance: a visitor's page is 503" 503 "$(status "$web/zh")"
expect "maintenance: a visitor's sign-in is 503" 503 "$(status -X POST "$admin/api/admin/auth/login")"
expect "maintenance: checks from the internal network pass" 200 \
  "$(docker compose exec -T app curl -sk -m 20 --connect-to ::caddy: -o /dev/null -w '%{http_code}' "$web/zh")"
rm -f state/flags/maintenance
expect "maintenance off: the site answers again" 200 "$(status "$web/zh")"

[ "$failed" = 0 ] && echo "entry: all checks passed"
