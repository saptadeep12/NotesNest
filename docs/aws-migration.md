# NotesNest backend AWS migration

The backend now has an AWS SAM definition for a Python 3.12 Lambda function
fronted by an API Gateway HTTP API. The target region is `ap-southeast-1`.
FastAPI routes and local Uvicorn behavior are unchanged. The function uses the
HTTP API `$default` stage, so `/api/v1/...` reaches the app without a stage
prefix. Mangum handles API Gateway HTTP API v2 events and forwards request
headers to ASGI.

## Build and deploy (Windows PowerShell)

Install Python 3.12, AWS SAM CLI, and Docker Desktop, start Docker, and configure
AWS credentials with permission to deploy CloudFormation/Lambda/API Gateway and
create or use the SAM deployment bucket. From `backend/`, configure the
non-secret values in the ignored `samconfig.toml` (`CorsOrigins`, `S3Bucket`,
`S3EndpointUrl`, and `S3Region`) before the first deployment. Its parameter
overrides are reused by the script; the template supplies defaults for any
non-secret parameter not listed there.

Enter the three secrets into the current PowerShell process without putting
their values in command history:

```powershell
function Set-SecretEnvironmentVariable {
    param([string]$Name)
    $secureValue = Read-Host $Name -AsSecureString
    [Environment]::SetEnvironmentVariable(
        $Name,
        ([System.Net.NetworkCredential]::new("", $secureValue)).Password,
        "Process"
    )
}
Set-SecretEnvironmentVariable DatabaseUrl
Set-SecretEnvironmentVariable S3AccessKeyId
Set-SecretEnvironmentVariable S3SecretAccessKey
```

Then run this single deployment command from `backend/`:

```powershell
.\scripts\deploy.ps1
```

If PowerShell's execution policy blocks local scripts, use this equivalent
single command:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\deploy.ps1
```

The script recreates `.sam-src/` with only `app/` and `requirements.txt`,
validates required runtime packages, runs `sam build --use-container`, and
checks the built function bundle for `app/` and its runtime dependencies before
deploying. Container builds target Lambda's Linux x86_64/Python 3.12 runtime and
do not require GNU Make. `DatabaseUrl`, `S3AccessKeyId`, and
`S3SecretAccessKey` are passed from process environment variables as deploy
overrides; the script never writes them to `samconfig.toml` and does not use
guided deployment. The unused `SecretKey` parameter was removed, so it is no
longer prompted. `.sam-src/`, `.aws-sam/`, and `samconfig.toml` are ignored by
Git. No VPC is configured.

## Lambda environment variables

| Environment variable | SAM parameter | Required configuration |
|---|---|---|
| `APP_NAME` | `AppName` | Optional; defaults to `NotesNest API`. |
| `APP_ENV` | `AppEnvironment` | Keep `production` to enable connection-per-request pooling for Neon. |
| `DATABASE_URL` | `DatabaseUrl` | Required. Use the Neon pooled PostgreSQL URL; marked `NoEcho`. |
| `CORS_ORIGINS` | `CorsOrigins` | Required for browser access. Comma-separated exact frontend origins, no trailing slash. |
| `STORAGE_BACKEND` | `StorageBackend` | Set to `s3` for Backblaze B2. |
| `STORAGE_DIR` | `StorageDir` | Defaults to `/tmp/storage`; local storage is not packaged. |
| `S3_BUCKET` | `S3Bucket` | Required for B2; replace the placeholder bucket name. |
| `S3_ENDPOINT_URL` | `S3EndpointUrl` | Required for B2, e.g. the endpoint for your B2 region. |
| `S3_REGION` | `S3Region` | Required for B2; use the region component of its endpoint, not the AWS deployment region. |
| `S3_ACCESS_KEY_ID` | `S3AccessKeyId` | Required for B2; marked `NoEcho`. |
| `S3_SECRET_ACCESS_KEY` | `S3SecretAccessKey` | Required for B2; marked `NoEcho`. |
| `S3_PRESIGN_SECONDS` | `S3PresignSeconds` | Optional; defaults to `300`. |
| `S3_FORCE_PATH_STYLE` | `S3ForcePathStyle` | Optional; defaults to `false`. |

`NoEcho` masks CloudFormation parameter values in stack displays; use the
account's normal secret-handling practices and do not put real values in source
control. The SAM template does not configure a VPC or frontend resources.

## Behavior and migration notes

- Existing `/api/v1` routes are retained. Successful GET responses keep their
  five-minute shared-cache header, except `/api/v1/health` and the file route.
  API Gateway HTTP API itself does not add a response cache.
- Production file requests still return a 307 redirect to a short-lived
  signed B2 URL.
- SQLAlchemy uses `NullPool` for production PostgreSQL connections, so checked
  out connections are closed after each request rather than kept across Lambda
  freeze/thaw cycles.
- Run Alembic migrations and `python -m app.manage sync` from a controlled
  machine using the existing workflow; neither runs during Lambda deployment.
- The retained Vercel config and Python version files are legacy artifacts;
  the AWS deployment does not use them.
