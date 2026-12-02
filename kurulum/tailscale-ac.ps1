# Telefonun bilgisayara Tailscale üzerinden ulaşmasını açar.
# Ajan yalnızca 127.0.0.1:47800 dinler; bu komut Tailscale'in o porta, yalnızca
# sizin Tailscale ağınızdan, geçerli HTTPS sertifikasıyla erişim vermesini sağlar.
# Funnel (internete açma) KULLANILMAZ ve kapalı olduğu denetlenir.

$ts = (Get-Command tailscale -ErrorAction SilentlyContinue).Source
if (-not $ts) { $ts = "C:\Program Files\Tailscale\tailscale.exe" }
if (-not (Test-Path $ts)) { Write-Host "Tailscale kurulu değil: https://tailscale.com/download/windows"; exit 1 }

& $ts serve --bg 47800
if ($LASTEXITCODE -ne 0) {
  Write-Host "serve açılamadı. Tailscale yönetim panelinde MagicDNS ve HTTPS Certificates açık olmalı."
  exit 1
}

$funnel = & $ts funnel status 2>&1 | Out-String
if ($funnel -match "Funnel on") {
  Write-Host "UYARI: Funnel açık görünüyor. İnternete açık olmamalı. Kapatmak için: tailscale funnel reset"
}

$ad = ((& $ts status --json | ConvertFrom-Json).Self.DNSName).TrimEnd(".")
Write-Host ""
Write-Host "Hazır. Telefonda Tailscale açıkken şu adrese gidin:"
Write-Host "  https://$ad"
