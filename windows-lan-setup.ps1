$ErrorActionPreference = 'Stop'
$Port = 8765
$RuleName = 'Alita Cyber Intel Dashboard 8765'
$LogPath = Join-Path $env:TEMP 'alita-dashboard-lan-result.json'

$WslOutput = & wsl.exe -d kali-linux hostname -I
$WslIp = [regex]::Match(($WslOutput -join ' '), '(?<!\d)(?:\d{1,3}\.){3}\d{1,3}(?!\d)').Value
$LanConfig = Get-NetIPConfiguration | Where-Object {
    $_.IPv4DefaultGateway -ne $null -and $_.NetAdapter.Status -eq 'Up'
} | Select-Object -First 1
$LanIp = $LanConfig.IPv4Address.IPAddress
if (-not $WslIp -or -not $LanIp) { throw 'Could not determine WSL or Windows LAN IPv4 address.' }

Set-Service iphlpsvc -StartupType Automatic
Start-Service iphlpsvc

& netsh interface portproxy delete v4tov4 listenaddress=$LanIp listenport=$Port | Out-Null
& netsh interface portproxy add v4tov4 listenaddress=$LanIp listenport=$Port connectaddress=$WslIp connectport=$Port
if ($LASTEXITCODE -ne 0) { throw "netsh portproxy creation failed with exit code $LASTEXITCODE" }

Get-NetFirewallRule -DisplayName $RuleName -ErrorAction SilentlyContinue | Remove-NetFirewallRule
New-NetFirewallRule -DisplayName $RuleName -Direction Inbound -Action Allow -Protocol TCP -LocalPort $Port -LocalAddress $LanIp -RemoteAddress LocalSubnet -Profile Any | Out-Null

Start-Sleep -Seconds 1
$Test = Test-NetConnection -ComputerName $LanIp -Port $Port -WarningAction SilentlyContinue
$Result = [ordered]@{
    configured = [bool]$Test.TcpTestSucceeded
    lan_url = "http://${LanIp}:$Port/"
    windows_lan_ip = $LanIp
    wsl_ip = $WslIp
    port = $Port
    firewall_scope = 'LocalSubnet only'
    timestamp = (Get-Date).ToString('o')
}
$Result | ConvertTo-Json | Set-Content -Encoding UTF8 $LogPath
$Result | Format-List
if (-not $Test.TcpTestSucceeded) { throw 'Port proxy was created, but the LAN listener test failed.' }
