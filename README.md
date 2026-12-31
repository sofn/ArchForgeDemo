# ArchForgeDemo

The public demo of [ArchForge](https://github.com/sofn/ArchForge): the C-end site and the admin console on one
host, rebuilt from the newest code and reset to its initial data once a day.

This repository holds only what is specific to the demo. The product lives in ArchForge, ArchForgeAdmin and
ArchForgeWeb; nothing here changes it.

```
            internet
               │ 80 / 443
         ┌─────▼─────┐
         │   caddy   │  certificates, what visitors may not do, the maintenance page
         └──┬─────┬──┘
  web host  │     │  admin host
         ┌──▼─────▼──┐
         │    app    │  the all-in-one image: nginx, both backends, the web server
         └──┬─────┬──┘
     ┌──────▼─┐ ┌─▼─────┐
     │postgres│ │ redis │  not reachable from outside; nothing here is backed up
     └────────┘ └───────┘
```

## What a visitor gets

| Account | Password | In the admin console | On the C-end site |
|---|---|---|---|
| `demo` | `DEMO_PASSWORD` (default `demo123`) | reads system management; creates, edits, deletes, reviews and publishes tasks and articles; full CRUD on the `demo_inventory` runtime table only | submits articles, edits and deletes their own |
| `demo.lead`, `demo.dev`, `demo.market` | the same | tasks and the dashboard only; they see 6, 4 and 4 tasks (data scope) | the same as `demo` |
| `admin` | `ADMIN_PASSWORD` in `.env`, not public | everything | — |

Closed on purpose: registration, password changes, TOTP binding/disable/recovery-code changes, profile updates,
password recovery and uploads (refused by caddy with
"演示环境不开放这个操作"); the log, online-user and monitoring pages (they show other visitors' addresses); the
chat page (no model key); meta-table designer, schema, import/export and every runtime table other than
`demo_inventory` (refused by caddy with 403, and never granted in `seed/`).

The linked ArchForgeAdmin permission-control PR makes system-management write controls follow the account's
permissions after it is merged and the demo image is rebuilt. Until then, the backend rejects unauthorized
writes. The gateway closes shared-account password and TOTP settings independently of product permissions.

## How it works

- **Every day at 02:00 (Asia/Shanghai)** the workflow `Build the demo image` checks out the three product
  repositories, builds the all-in-one image, starts this demo from it on the runner with the command the host
  uses, checks what the entry lets a visitor do, and only then pushes `ghcr.io/<owner>/archforge-demo:latest`.
- **On a pull request**, `Demo PR` builds and checks the same stack with read-only repository permissions.
  It does not publish an image. Product sources are pinned to exact reviewed commits in `.github/product-refs.json`;
  the daily main build uses the product repositories' `main`.
- **Every day at `REBUILD_AT` (default 04:00)** the host runs `bin/demo rebuild`:
  1. pull the image (if that fails, keep the one already here);
  2. switch the maintenance page on;
  3. remove the application, drop the database, empty Redis;
  4. start the application: it migrates the empty database and loads the product's demo data;
  5. stop only `app`, run the one-shot `meta-migrate` Flyway container (`flyway_schema_history_demo_inventory`,
     baseline `0`, `migrations/V1__demo_inventory.sql`) to create `meta_demo_inventory`, then run the product
     `server-admin` jar once with `arch-forge.meta.sync.mode=import`, `table=demo_inventory`, `apply=true`,
     `arch-forge.scheduler.enabled=false` and `arch-forge.meta.source=db` (`/app/meta` mounted read-only) to
     register the git-managed definition in `db` — import never runs DDL — and start `app` again;
  6. load `seed/*.sql`: the `demo` account and its role, passwords, lifecycle exemption, a notice, a welcome
     article, and the inventory menu, four CRUD permissions and starter row;
  7. run `ci/check-meta.py` and check the result through caddy, the way a visitor reaches it;
  8. all checks pass: remember this image as the last good one and switch the maintenance page off.
     A check fails: do steps 3–7 again with the last good image. That fails too: stay on the maintenance page.

A reset and an update are the same operation, so there is one command for both.

For local checks, set `COMPOSE_PROJECT_NAME` to a unique name and use free ports. The last-good image tag and
image pruning are restricted to that project. New published demo images carry the `archforge.demo.project`
label; older unlabeled images are retained rather than removed across projects. Run `ci/check-entry.sh` only on
an isolated test stack because it deliberately enables maintenance mode.

## Set up once

Preview the proposed main protection with `python3 ci/protect-main.py --repo sofn/ArchForgeDemo`. After reviewing
the `Demo PR` check and the settings in `.github/main-protection.json`, the owner may add `--apply` to protect an
unprotected branch. The script preserves existing protection. Admin bypass remains available for the project's
single owner; other contributors need an approved pull request and passing checks. No settings change occurs
during the preview or the PR build.

**GitHub**

1. Create this repository and push it.
2. Run the workflow once: Actions → `Build the demo image` → Run workflow.
3. Make the package public: your profile → Packages → `archforge-demo` → Package settings → Change visibility.
   The host then pulls without credentials, and GitHub holds no credentials of the host.

**DNS**: two records pointing at the host, one per site. Caddy needs both to resolve before it can get
certificates. Ports 80 and 443 must be open.

**The host** (x86-64 Linux, 4 GB of memory or more, Docker with the compose plugin, `openssl`, `cron`):

```bash
git clone https://github.com/<owner>/ArchForgeDemo.git && cd ArchForgeDemo
cp .env.example .env
# edit .env: DEMO_WEB_HOST, DEMO_ADMIN_HOST, and APP_IMAGE if the owner is not sofn
bin/demo init       # fills in the secrets in .env, schedules the daily rebuild in your crontab
bin/demo rebuild    # the first start; about a minute after the image is pulled
```

`bin/demo init` prints nothing secret. The admin password is `ADMIN_PASSWORD` in `.env`.

### If the host already serves 80/443

Do not stop the host's existing web server. Caddy can sit behind it: set these in `.env` before `bin/demo init`:

```
CADDY_BIND_HOST=127.0.0.1:
HTTP_PORT=18080
HTTPS_PORT=18443
CADDY_AUTO_HTTPS_OPTION="auto_https off"
CADDY_TLS_DIRECTIVE=
CADDY_SITE_PORT=:80
CADDY_XFF_DIRECTIVE="header_up X-Forwarded-For {http.request.header.X-Forwarded-For}"
DEMO_SCHEME=http
TRUSTED_PROXY_HOPS=2
```

The outer proxy must terminate TLS with a certificate covering both host names, forward HTTP to
`127.0.0.1:18080`, and set `X-Forwarded-Proto: https`, `X-Forwarded-For: $remote_addr` (replace, do not append, so
a forged header cannot buy a new rate-limit bucket) and `X-Demo-Via-Edge: 1` (so the maintenance page also covers
visitors coming from outside the docker network). Because `CADDY_XFF_DIRECTIVE` replaces caddy's usual
append-with-peer behavior, only the nginx inside the image is a trusted hop (`TRUSTED_PROXY_HOPS=2`). Example nginx
vhost:

```nginx
server {
    listen 1443 ssl;
    server_name demo.example.com admin-demo.example.com;
    ssl_certificate     /etc/letsencrypt/live/example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/example.com/privkey.pem;
    client_max_body_size 2M;
    location / {
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto https;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Demo-Via-Edge 1;
        proxy_pass http://127.0.0.1:18080;
    }
}
```

On a host with less than 4 GB of free memory, also lower the JVM heaps in `.env`, for example
`JAVA_ADMIN_OPTS="-Xmx384m -DLOG_PATH=/app/logs/server-admin -Darch-forge.flyway.demo-data=true"` and
`JAVA_WEB_OPTS="-Xmx256m -DLOG_PATH=/app/logs/server-web"` (quote values containing spaces: `bin/demo` sources
`.env` as shell).

## Operate

After the monitoring PR is merged, `Demo Site Monitor` probes both HTTPS applications and the seeded article
API every 15 minutes. Invalid TLS, timeouts, maintenance responses and invalid API data fail the run. It creates
one outage issue, updates it while the fault persists, and closes only its own bot-created reports on recovery.
The probe JSON remains attached even when a run fails.

Run `python3 ci/check-site.py` for a read-only probe. Local validation uses
`python3 -m unittest discover -s ci -p test_check_site.py` and `node --test ci/test_monitor_issue.mjs`;
the issue tests use a mocked GitHub client and create no real issues.

| I want to | Do |
|---|---|
| see what is running | `bin/demo status` |
| reset the site now | `bin/demo rebuild` |
| read why the nightly run failed | `tail -n 40 state/rebuild.log`, then `state/logs/server-admin/error.log` |
| change the public password or the rebuild time | edit `.env`, then `bin/demo init` (reschedules) and `bin/demo rebuild` |
| change what visitors may do | edit `caddy/Caddyfile` or `seed/`, then `bin/demo rebuild` and `ci/check-entry.sh` |
| update this repository on the host | `git pull && bin/demo rebuild` |
| stop the site | `docker compose down` (add `-v` to delete the data and the certificates too) |

`bin/demo rebuild` exits with 0 when the newest image runs, 2 when it went back to the last good image, 1 when the
site is left on the maintenance page.

## When something is wrong

| What you see | What it means | What to do |
|---|---|---|
| `result=rolled-back` in `bin/demo status` | the newest image did not start or failed a check; the site runs the previous one | open the latest workflow run and the product commits since the last good image; the next good image fixes it by itself |
| the first rebuild fails every check with `got 000` | caddy has no certificate for the two names yet | check the DNS records and that ports 80 and 443 are open; `docker compose logs caddy`; then `bin/demo rebuild` |
| the maintenance page in the morning | the rebuild failed and there was no good image to go back to | `tail state/rebuild.log`; fix; `bin/demo rebuild` |
| the workflow is red at "Refuse write endpoints…" | the product gained a write endpoint that needs a login but no permission | decide whether shared public accounts may call it; block it in `caddy/Caddyfile` or list it in `ci/reviewed-open-endpoints.txt` |
| the seed stops with "accounts the demo does not know" | the product now ships another enabled account | give it a password in `seed/20-passwords.sql` (or disable it there) and add it to the list in that file |
| every visitor gets "请求过于频繁" after a few logins | the backends see one address for everybody | `docker compose exec redis redis-cli --scan --pattern 'rate:limit:*'` must show visitors' addresses, not a 172.x one; if it does not, Docker on this host hides them (rootless mode, or `userland-proxy` without iptables) |
| `compose up` says the address pool overlaps | another network on the host uses 172.30.0.0/24 | set `INTERNAL_SUBNET` in `.env` to a free /24 |

## Files

The inventory page uses the git-managed definition `meta/demo_inventory.yaml`. Rebuild first starts the product
to migrate its core schema, then runs the private Flyway tool profile with its own inventory history table and
imports the definition using the product admin jar (scheduler disabled). It restarts the app and seeds one row,
the inventory menu and four table CRUD permissions (`list`, `add`, `edit`, `remove`). Only inventory CRUD is
open at the gateway; designer, schema, import/export and other tables remain closed. `ci/check-meta.py` checks
real catalog/CRUD and denial through the gateway, removes its own test row, and never prints login credentials.
No schema auto-update is used. Because V31 sets `password_change_required = TRUE` for the initial admin hash and
`DEFAULT TRUE` for new accounts while the gateway forbids password changes, `seed/10-visitor-role-and-account.sql`
inserts the `demo` row with `password_change_required = FALSE` and `seed/20-passwords.sql` clears the flag for all
five accounts right where it assigns their fresh non-initial passwords (after Flyway, before checks) — the
exemption lives solely in demo seed SQL, never as username logic in Java. PR validation builds the exact
reviewed commits in `.github/product-refs.json`; the daily main rebuild still uses the product repositories' main branches.

```
compose.yml                        four runtime containers plus the private meta-migrate Flyway profile
caddy/Caddyfile                    the two sites, what is refused, the maintenance page
migrations/V1__demo_inventory.sql  code-managed physical DDL for meta_demo_inventory (private Flyway history)
meta/demo_inventory.yaml           git-managed metadata definition imported by the admin jar CLI
seed/                              SQL loaded after every rebuild: visitor role/account, passwords + lifecycle exemption, inventory grants, welcome texts
bin/demo                           init · rebuild · status
ci/open-endpoints.py               the review gate the workflow runs before it builds
ci/reviewed-open-endpoints.txt     what that gate accepts, and why
ci/check-entry.sh                  what a visitor may and may not do at the entry, asked of a running stack
ci/check-meta.py                   real demo_inventory CRUD, denial and public/admin lifecycle-exemption checks
.github/product-refs.json          exact reviewed backend/Admin/Web commits for PR builds
.github/workflows/build-image.yml  the daily image
state/                             created on the host, not in git: logs, the maintenance flag, the last result
```
