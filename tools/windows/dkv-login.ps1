# DKV eCharge for Home Assistant - login helper for Windows.
# Receives the DKV app address com.dkv-mobility.app://oauth2redirect?... after
# the DKV login in the browser and opens the matching Home Assistant page,
# so the setup dialog continues by itself (like the DKV app).
# It only forwards logins started by the Home Assistant integration
# (state "ha1.<address>.<random>"); everything else is ignored.
param([string]$Url)

function Show-Error([string]$Text) {
    Add-Type -AssemblyName PresentationFramework
    [System.Windows.MessageBox]::Show($Text, "DKV eCharge") | Out-Null
}

try {
    $i = $Url.IndexOf('?')
    if ($i -lt 0) { throw "Keine Anmeldedaten in der Adresse." }
    $query = $Url.Substring($i + 1)
    $state = $null
    foreach ($pair in $query.Split('&')) {
        $kv = $pair.Split('=', 2)
        if ($kv[0] -eq 'state' -and $kv.Count -eq 2) { $state = [uri]::UnescapeDataString($kv[1]) }
    }
    if (-not $state -or -not $state.StartsWith('ha1.')) {
        throw "Diese Anmeldung wurde nicht von Home Assistant gestartet."
    }
    $b64 = $state.Split('.')[1].Replace('-', '+').Replace('_', '/')
    switch ($b64.Length % 4) { 2 { $b64 += '==' } 3 { $b64 += '=' } }
    $ha = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($b64))
    if ($ha -notmatch '^https?://[^\s/?#]+$') { throw "Ungültige Home-Assistant-Adresse: $ha" }
    Start-Process ($ha + '/api/dkv_echarge/login?' + $query)
}
catch {
    Show-Error ("Die DKV-Anmeldung konnte nicht an Home Assistant übergeben werden.`n`n" + $_.Exception.Message)
}
