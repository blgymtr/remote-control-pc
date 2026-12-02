# Ajanı Windows oturumu açılınca, pencere göstermeden ve normal kullanıcı yetkisiyle başlatır.
# Yönetici yetkisi gerekmez; normal PowerShell'de çalıştırın. Kaldırmak için: .\otomatik-baslat.ps1 -Kaldir

param([switch]$Kaldir)
$ad = "remote-control-your-pc"

if ($Kaldir) {
  Unregister-ScheduledTask -TaskName $ad -Confirm:$false
  Write-Host "Otomatik başlatma kaldırıldı."
  exit
}

$py = (& python -c "import sys; print(sys.executable)").Trim()
$pyw = Join-Path (Split-Path $py) "pythonw.exe"
if (-not (Test-Path $pyw)) { $pyw = $py }
$betik = Join-Path (Split-Path $PSScriptRoot) "agent\rcp.py"

$eylem = New-ScheduledTaskAction -Execute $pyw -Argument "`"$betik`"" -WorkingDirectory (Split-Path $betik)
$tetik = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$kim = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
$ayar = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName $ad -Action $eylem -Trigger $tetik -Principal $kim -Settings $ayar -Force | Out-Null
Write-Host "Kuruldu. Bir sonraki oturum açılışında ajan kendiliğinden başlar."
