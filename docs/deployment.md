# Deployment

NotesNest deploys its frontend to Cloudflare Workers and its FastAPI backend
to AWS Lambda behind API Gateway HTTP API. Neon Postgres is the database and
Backblaze B2 is the primary PDF store through its S3-compatible API. The
application remains provider-neutral through the `S3_*` settings. See the
[AWS migration guide](aws-migration.md) for backend deployment details.

## Neon Postgres

Create a Neon project near the AWS region and the students. Copy both
connection strings. Use the pooled string for the AWS backend and the direct,
unpooled string for migrations:

```powershell
cd backend
$env:DATABASE_URL = "<NEON_DIRECT_CONNECTION_STRING>"
.\.venv\Scripts\alembic.exe upgrade head
Remove-Item Env:DATABASE_URL
```

## Backblaze B2

Create a private B2 bucket. From the bucket details, note the S3 endpoint and
region, such as `https://s3.us-west-004.backblazeb2.com`. Create an Application
Key restricted to that bucket with read and write access. Save the `keyID` and
`applicationKey` immediately; do not use the master key.

Create `backend/.env.production` locally:

```text
APP_ENV=production
DATABASE_URL=<NEON_POOLED_CONNECTION_STRING>
STORAGE_BACKEND=s3
S3_BUCKET=<bucket name>
S3_ENDPOINT_URL=https://s3.<region>.backblazeb2.com
S3_REGION=<region from the endpoint>
S3_ACCESS_KEY_ID=<keyID>
S3_SECRET_ACCESS_KEY=<applicationKey>
S3_PRESIGN_SECONDS=300
S3_FORCE_PATH_STYLE=false
```

Verify the bucket before syncing:

```powershell
python -m app.manage --env-file .env.production check-storage
```

B2 provides 10 GB of storage free. Downloads are free up to 3x the average
monthly stored data; a small PDF library should normally remain within that
allowance, but monitor actual usage.

## Other S3-compatible providers

| Provider | Endpoint/region | Status |
| --- | --- | --- |
| Cloudflare R2 | `https://<account-id>.r2.cloudflarestorage.com`, region `auto` | Same settings; not tested against the real service |
| AWS S3 | Provider endpoint and AWS region | Same settings; not tested against the real service |
| Neon Object Storage | Provider endpoint; `S3_FORCE_PATH_STYLE=true` | Available only in some Neon regions; egress shares the Free-plan transfer allowance and can suspend Postgres if exceeded; not tested |

No provider has been tested against the real service yet. The
`check-storage` command is the verification step for the owner.

## Cloudflare Workers frontend

Create a Workers Builds project for this repository. Set the root directory to
`frontend`. The frontend uses vinext to run the Next.js App Router on Workers;
it is not a static export, so do not configure a Pages output directory.

| Setting | Value |
| --- | --- |
| Root directory | `frontend` |
| Build command | `npm run build` |
| Deploy command | `npm run deploy` |
| Node.js version | `24.22.1` (selected by `frontend/.nvmrc`) |

Set these as Workers Builds **build variables**. Both values are public and
are embedded into the frontend at build time; they are not runtime secrets.

| Variable | Value |
| --- | --- |
| `NEXT_PUBLIC_API_URL` | The AWS API Gateway HTTP API base URL, without an `/api/v1` suffix |
| `NEXT_PUBLIC_SITE_URL` | The canonical production frontend origin, such as `https://notesnest.example.com` |

`NEXT_PUBLIC_API_URL` is used by browser requests for API data and resource
files. `NEXT_PUBLIC_SITE_URL` is used for canonical metadata, `robots.txt`,
and `sitemap.xml`. Update the backend's `CORS_ORIGINS` setting to include the
production frontend origin. The API URL must be reachable over HTTPS from
visitors' browsers.

From `frontend`, `npm run dev` continues to run the standard Next.js local
development server. `npm run dev:vinext` runs the Cloudflare-compatible
development server, `npm run build` builds the Worker, `npm run preview`
previews the built Worker locally, and `npm run deploy` deploys it after
Cloudflare CLI authentication. The build and deploy commands run from the
Workers Builds project; no separate output-directory setting is needed.

## Adding content

Put question papers in `backend/storage/<COURSE_CODE>/pyq/`. Use
`CAT-2025.pdf` for a single CAT, or `CAT1-2025.pdf`, `CAT2-2025.pdf`, `FAT-Theory-2025.pdf`, and
`FAT-Lab-2025.pdf`; separators may be hyphens, underscores, or spaces and
matching is case-insensitive. The subject page shows CAT and FAT tabs, splits
FAT into Theory and Lab, and shows Notes or Other only when those groups have
files. Unrecognised PYQs are kept under Other with a warning during sync.

Run `python -m app.manage --env-file .env.production sync-files` after adding
or replacing PDFs. In S3 mode, uploads include SHA-256 metadata and later
syncs compare content hashes rather than file size, so replacing a PDF with
another file of the same size is detected. Older objects without this
metadata are uploaded once. Use `sync-files --force` (or `sync --force`) to
re-upload every PDF. The summary reports new uploads, changed uploads,
unchanged files, and removals.

To remove old placeholder terms or retired subjects, run
`python -m app.manage --env-file .env.production sync --prune`. Pruning
permanently deletes unlisted terms, subjects, resources, and stored files;
review the printed plan and confirm, or use `--yes` deliberately.

### Troubleshooting: `uv lock ... No project table found`

Do not add a partial `pyproject.toml` to `backend/`. Keep Ruff configuration
in `ruff.toml`, pytest configuration in `pytest.ini`, and runtime dependencies
in `requirements.txt`.

### Browser shows a CORS error but the API returns 200

Check that the backend's `CORS_ORIGINS` includes the exact production
Cloudflare frontend origin, then redeploy the backend. CORS allows only the
exact origins listed there; do not rely on temporary preview deployment URLs.
