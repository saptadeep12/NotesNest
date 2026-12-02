$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$BackendRoot = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "parameter_overrides.ps1")

$RequiredSecrets = @("DatabaseUrl", "S3AccessKeyId", "S3SecretAccessKey")
$AllowedParameters = @(
    "AppName",
    "AppEnvironment",
    "CorsOrigins",
    "StorageBackend",
    "StorageDir",
    "S3Bucket",
    "S3EndpointUrl",
    "S3Region",
    "S3PresignSeconds",
    "S3ForcePathStyle"
)

foreach ($name in $RequiredSecrets) {
    if ([string]::IsNullOrWhiteSpace([Environment]::GetEnvironmentVariable($name))) {
        throw "Required environment variable '$name' is not set."
    }
}

$PythonCommand = Get-Command py -ErrorAction SilentlyContinue
if ($PythonCommand) {
    $PythonExecutable = $PythonCommand.Source
    $PythonPrefix = @("-3.12")
} else {
    $PythonCommand = Get-Command python -ErrorAction SilentlyContinue
    if (-not $PythonCommand) {
        throw "Python 3.12 is required. Install it and ensure 'py -3.12' or 'python' is available."
    }
    $PythonExecutable = $PythonCommand.Source
    $PythonPrefix = @()
}

Push-Location $BackendRoot
try {
    $pythonVersion = & $PythonExecutable @PythonPrefix --version 2>&1
    if ($LASTEXITCODE -ne 0 -or $pythonVersion -notmatch "Python 3\.(\d+)") {
        throw "A Python 3.11+ interpreter is required to prepare the Lambda package."
    }
    if ([int]$Matches[1] -lt 11) {
        throw "A Python 3.11+ interpreter is required to prepare the Lambda package."
    }

    $prepareScript = Join-Path $BackendRoot "scripts\prepare_lambda.py"
    & $PythonExecutable @PythonPrefix $prepareScript
    if ($LASTEXITCODE -ne 0) {
        throw "Lambda source preparation failed (exit code $LASTEXITCODE)."
    }

    $StagingDirectory = Join-Path $BackendRoot ".sam-src"
    $StagedRequirements = Join-Path $StagingDirectory "requirements.txt"
    if (-not (Test-Path -LiteralPath $StagingDirectory -PathType Container)) {
        throw "SAM source directory is missing: $StagingDirectory"
    }
    if (-not (Test-Path -LiteralPath (Join-Path $StagingDirectory "app") -PathType Container)) {
        throw "SAM source is missing app/: $StagingDirectory"
    }
    if (-not (Test-Path -LiteralPath (Join-Path $StagingDirectory "app\lambda_handler.py") -PathType Leaf)) {
        throw "SAM source is missing app\lambda_handler.py: $StagingDirectory"
    }
    if (-not (Test-Path -LiteralPath $StagedRequirements -PathType Leaf)) {
        throw "SAM source is missing requirements.txt: $StagedRequirements"
    }

    $requiredPackages = @(
        "fastapi",
        "sqlalchemy",
        "pydantic",
        "pydantic-settings",
        "psycopg",
        "boto3",
        "botocore",
        "mangum"
    )
    $declaredPackages = @{}
    foreach ($line in Get-Content -LiteralPath $StagedRequirements) {
        if ($line -match "^\s*([A-Za-z0-9_.-]+)(?:\[[^\]]+\])?\s*(?:[<>=!~;]|$)") {
            $declaredPackages[$Matches[1].ToLowerInvariant()] = $true
        }
    }
    foreach ($package in $requiredPackages) {
        if (-not $declaredPackages.ContainsKey($package)) {
            throw "Runtime dependency '$package' is missing from .sam-src\requirements.txt."
        }
    }

    $SamCommand = Get-Command sam -ErrorAction SilentlyContinue
    if (-not $SamCommand) {
        throw "AWS SAM CLI was not found. Install it and ensure 'sam' is on PATH."
    }

    & $SamCommand.Source build --use-container
    if ($LASTEXITCODE -ne 0) {
        throw "sam build failed (exit code $LASTEXITCODE)."
    }

    $BundleDirectory = Join-Path $BackendRoot ".aws-sam\build\NotesNestFunction"
    if (-not (Test-Path -LiteralPath $BundleDirectory -PathType Container)) {
        throw "Built Lambda bundle is missing: $BundleDirectory"
    }
    if (-not (Test-Path -LiteralPath (Join-Path $BundleDirectory "app") -PathType Container)) {
        throw "Built Lambda bundle is missing app/: $BundleDirectory"
    }
    if (-not (Test-Path -LiteralPath (Join-Path $BundleDirectory "app\lambda_handler.py") -PathType Leaf)) {
        throw "Built Lambda bundle is missing app\lambda_handler.py: $BundleDirectory"
    }
    foreach ($module in @(
        "fastapi",
        "sqlalchemy",
        "pydantic",
        "pydantic_settings",
        "psycopg",
        "psycopg_binary",
        "boto3",
        "botocore",
        "mangum"
    )) {
        if (-not (Test-Path -LiteralPath (Join-Path $BundleDirectory $module) -PathType Container)) {
            throw "Built Lambda bundle is missing dependency '$module': $BundleDirectory"
        }
    }

    $configOverrides = @{}
    $SamConfig = Join-Path $BackendRoot "samconfig.toml"
    if (Test-Path -LiteralPath $SamConfig -PathType Leaf) {
        $readOverridesScript = Join-Path $PSScriptRoot "read_overrides.py"
        $configJson = & $PythonExecutable @PythonPrefix $readOverridesScript $SamConfig
        if ($LASTEXITCODE -ne 0) {
            throw "Could not read safe parameter overrides from samconfig.toml."
        }
        if ($configJson) {
            $parsedConfig = ConvertFrom-Json -InputObject ($configJson -join "`n")
            foreach ($property in $parsedConfig.PSObject.Properties) {
                if ($AllowedParameters -contains $property.Name) {
                    $configOverrides[$property.Name] = [string]$property.Value
                }
            }
        }
    }

    $parameterOverrides = @()
    foreach ($key in $configOverrides.Keys) {
        $parameterOverrides += ConvertTo-SamParameterOverride -Key $key -Value $configOverrides[$key]
    }
    foreach ($name in $RequiredSecrets) {
        $value = [Environment]::GetEnvironmentVariable($name)
        $parameterOverrides += ConvertTo-SamParameterOverride -Key $name -Value $value
    }

    $deployArguments = @(
        "deploy",
        "--no-confirm-changeset",
        "--region",
        "ap-southeast-1",
        "--stack-name",
        "notesnest-backend",
        "--resolve-s3",
        "--capabilities",
        "CAPABILITY_IAM",
        "--parameter-overrides"
    ) + $parameterOverrides
    & $SamCommand.Source @deployArguments
    if ($LASTEXITCODE -ne 0) {
        throw "sam deploy failed (exit code $LASTEXITCODE)."
    }
} finally {
    Pop-Location
}
