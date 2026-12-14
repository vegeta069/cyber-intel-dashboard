$ErrorActionPreference = 'Stop'
$Port = 8765
$RuleName = 'Alita Cyber Intel Dashboard 8765'
$LanConfig = Get-NetIPConfiguration | Where-Object {
    $_.IPv4DefaultGateway -ne $null -and $_.NetAdapter.Status -eq 'Up'
} | Select-Object -First 1
$LanIp = $LanConfig.IPv4Address.IPAddress
& netsh interface portproxy delete v4tov4 listenaddress=$LanIp listenport=$Port | Out-Null
Get-NetFirewallRule -DisplayName $RuleName -ErrorAction SilentlyContinue | Remove-NetFirewallRule
Write-Output "Removed LAN port proxy and firewall rule for ${LanIp}:$Port"
