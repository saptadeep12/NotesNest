. (Join-Path $PSScriptRoot "..\scripts\parameter_overrides.ps1")

$origins = "https://notesnest.example,https://preview.notesnest.example"
$formattedOrigins = ConvertTo-SamParameterOverride -Key "CorsOrigins" -Value $origins
if ($formattedOrigins -cne 'CorsOrigins="https://notesnest.example,https://preview.notesnest.example"') {
    throw "Comma-separated origins were not preserved in the SAM parameter override."
}

$appName = ConvertTo-SamParameterOverride -Key "AppName" -Value 'NotesNest "API"'
if ($appName -cne 'AppName="NotesNest \"API\""') {
    throw "Quotes were not escaped in the SAM parameter override."
}

$secretOverride = ConvertTo-SamParameterOverride -Key "S3SecretAccessKey" -Value "test-only-secret"
if (@($secretOverride).Count -ne 1) {
    throw "Secret parameter formatting returned an unexpected number of values."
}
