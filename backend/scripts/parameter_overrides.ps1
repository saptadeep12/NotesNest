function ConvertTo-SamParameterOverride {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Key,
        [Parameter(Mandatory = $true)]
        [AllowEmptyString()]
        [string]$Value
    )

    $escapedValue = $Value.Replace('"', '\"')
    return ('{0}="{1}"' -f $Key, $escapedValue)
}
