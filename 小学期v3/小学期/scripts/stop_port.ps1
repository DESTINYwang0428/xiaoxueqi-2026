param(
    [Parameter(Mandatory = $true)]
    [int]$Port
)

$ErrorActionPreference = "SilentlyContinue"

$processIds = Get-NetTCPConnection -LocalPort $Port |
    Where-Object { $_.OwningProcess -and $_.OwningProcess -gt 0 } |
    Select-Object -ExpandProperty OwningProcess -Unique

foreach ($processId in $processIds) {
    try {
        Stop-Process -Id $processId -Force
    } catch {
    }
}
