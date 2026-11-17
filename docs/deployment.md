# Day 17: Free deployment

## Provider comparison

Limits and prices below are snapshots from provider documentation. Free tiers
can change; recheck the linked pricing pages before creating accounts.

| Provider/plan | Idle behavior | Database/queue storage | Price |
| --- | --- | --- | --- |
| Railway Free (API and Celery worker) | No idle-sleep promise; compute is usage-metered and limited by the included monthly credit. | Up to 0.5 GB RAM and 1 vCPU per service; 3 services/project; 1 GB ephemeral service storage and a 500 MB max volume. | $0 plan with $1/month usage credit; usage beyond included credit can cost money. |
| Neon Free (PostgreSQL) | Database compute scales to zero after 5 minutes idle. | 1 GB/project; 100 CU-hours/project. | $0/month. |
| Upstash Free (Redis) | Managed queue backend; command and bandwidth quotas apply. | 250 MB, 500K commands/month, 10 GB monthly bandwidth. | $0/month. |
| Render Free alternative | Web service sleeps after 15 idle minutes; free web services wake on request. | Free Postgres is 1 GB and expires after 30 days; free services have ephemeral filesystems. Other service types, including dedicated background workers, do not get Free instances. | $0/month, but unsuitable for this always-on queue-worker demo. |

**Choice:** Railway Free for the API and worker, Neon Free for PostgreSQL, and
Upstash Free for Redis. This gives the Celery worker its own process while
using managed database and queue services. It is a learning/demo deployment,
not a production SLA: Railway's credit and memory limits are small, and Neon
can have a cold start after scaling to zero. Do not add a payment method or
upgrade if the requirement is strictly $0; stop if a provider requests paid
usage.

Sources:

- [Railway pricing](https://railway.com/pricing) and
  [Railway services](https://docs.railway.com/services)
- [Neon pricing](https://neon.com/pricing)
- [Upstash Redis pricing](https://upstash.com/pricing/redis)
- [Render free plan limits](https://render.com/docs/free)

## Safe hosted demo data

The deployment image contains only the synthetic `DEMO-001` employee and
training-only rate fixtures in `deploy_data/`. It does not load the project's
employee/payroll CSVs. The fixtures are explicitly labeled sample/training
values; do not use them to calculate real compensation or statutory
obligations.

The Docker build excludes `.env` files and the repository's `03_Data/`
directories. Enter all connection strings, the JWT secret, and the bootstrap
account password through provider environment-variable settings only. Do not
copy them into the Dockerfile, image, repository, or chat.

## Create the free services

Create a Railway project with two services named `api` and `worker`, both
using this repository and its `Dockerfile`. Create a Neon project and an
Upstash Redis database in nearby regions. Railway's free plan allows up to
three services, which is enough for the API and worker.

Set these variables for both Railway services:

| Variable | Value |
| --- | --- |
| `APP_ENV` | `production` |
| `DATABASE_URL` | Neon direct connection string (not the `-pooler` host), with TLS/SSL enabled |
| `REDIS_URL` | Upstash TLS connection URL (`rediss://...`) |
| `SECRET_KEY` | A newly generated random value; generate locally with `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `DATA_DIR` | `/app/deploy_data` |

Set these additional variables on **api only**. They create the initial
synthetic demo owner account during the one-time seed:

| Variable | Value |
| --- | --- |
| `BOOTSTRAP_ADMIN_USERNAME` | A new demo username |
| `BOOTSTRAP_ADMIN_PASSWORD` | A unique password with at least 12 characters |

Do not use a real employee's name or password for this demonstration. Railway
variables are injected at runtime; do not import `.env.example` placeholders
as secrets.

Configure the `api` service:

- Pre-deploy command: `alembic upgrade head && python -m scripts.seed_demo`
- Start command: use the Dockerfile default (it binds to Railway's `PORT`)
- Healthcheck path: `/api/v1/health`
- Generate a public domain in the service's Networking settings

Configure the `worker` service start command:

```text
celery -A app.celery_app:celery_app worker --loglevel=info --concurrency=1
```

The concurrency limit is intentional for the free plan's 0.5 GB per-service
memory ceiling. The worker and API must use the same `DATABASE_URL` and
`REDIS_URL`.

Railway's GitHub integration deploys from a connected **branch**, not a Git
tag. To deploy the exact `v1.0.0-rc1` source with the CLI, first ensure the tag
is available locally and check it out:

```powershell
git fetch --tags
git checkout v1.0.0-rc1
railway login
railway link
railway up --service api
railway up --service worker
```

Select the existing Railway project/environment when prompted. Railway CLI
uploads the checked-out source; it does not print or require pasting provider
secrets into chat. If you instead connect the GitHub repository for automatic
deploys, Railway tracks the selected branch, and new commits on that branch
will deploy.

After deployment, the UI is at `/`, API docs at `/api/v1/docs`, and health at
`/api/v1/health`. Sign in with the synthetic demo owner username/password
configured in Railway's environment settings.

## Smoke test

Set the public service URL locally, then run the test. The script prompts for
the username and password without echoing the password:

```powershell
$env:LEDGERFORGE_BASE_URL = "https://<your-railway-domain>"
python smoke_test.py
```

The smoke test queues one month of payroll, waits for the Celery result,
approves that synthetic demo run so its ledger entry is included in the
integrity checks, and confirms that a PDF payslip can be downloaded. It uses
`2025-04` by default; override it with `SMOKE_PAYROLL_START_MONTH` only when
sample tax parameters exist for that financial year. This test changes the
hosted demo database.

## Export and verify live data

Export only after the smoke payroll has completed. The export contains
employee, payroll, and accounting rows; store it outside the repository and
keep it private. From the repository checkout linked to the Railway project,
use `railway run` to supply the API service's runtime variables without
copying the Neon connection string into a file:

```powershell
railway run --service api python -m scripts.export_live_data --output "$env:USERPROFILE\ledgerforge-live-export"
python verify_ledgerforge.py checks --data "$env:USERPROFILE\ledgerforge-live-export"
```

Do not commit the export. If additional payroll runs are created through the
UI, approve them before running the ledger consistency checks.
