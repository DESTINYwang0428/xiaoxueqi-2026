$ErrorActionPreference = "SilentlyContinue"

$privateRanges = @(
    "^192\.168\.",
    "^10\.",
    "^172\.(1[6-9]|2[0-9]|3[0-1])\."
)

$addresses = Get-NetIPAddress -AddressFamily IPv4 |
    Where-Object {
        $isPrivate = $false
        foreach ($range in $privateRanges) {
            if ($_.IPAddress -match $range) {
                $isPrivate = $true
                break
            }
        }
        $_.AddressState -eq "Preferred" -and
        $_.IPAddress -ne "127.0.0.1" -and
        $_.IPAddress -notlike "198.18.*" -and
        $isPrivate
    } |
    Sort-Object @{
        Expression = {
            if ($_.InterfaceAlias -match "WLAN|Wi-Fi|无线") { 0 }
            elseif ($_.InterfaceAlias -match "以太网|Ethernet") { 1 }
            else { 2 }
        }
    }, InterfaceMetric

$ip = $addresses | Select-Object -First 1 -ExpandProperty IPAddress
if (-not $ip) {
    $ip = "127.0.0.1"
}

Write-Output $ip
