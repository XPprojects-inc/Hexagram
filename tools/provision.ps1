# Personal build provisioning, PowerShell 7. No application key in the source tree.
$ErrorActionPreference = 'Stop'
$folder = Join-Path $env:LOCALAPPDATA 'Hexagram'
New-Item -ItemType Directory -Force -Path $folder | Out-Null
$path = Join-Path $folder 'appkeys.dpapi'
$utf8 = [Text.Encoding]::UTF8
$scope = [Security.Cryptography.DataProtectionScope]::CurrentUser
if (Test-Path -LiteralPath $path) {
    $plain = [Security.Cryptography.ProtectedData]::Unprotect([IO.File]::ReadAllBytes($path),$null,$scope)
    $credentials = $utf8.GetString($plain) | ConvertFrom-Json
} else {
    $id = [Console]::ReadLine()
    $hash = [Console]::ReadLine()
    if ($id -notmatch '^[1-9][0-9]{0,9}$' -or $hash -notmatch '^[0-9a-fA-F]{32}$') {throw 'Invalid API configuration'}
    $pin = -join (1..16 | ForEach-Object { [Security.Cryptography.RandomNumberGenerator]::GetInt32(10) })
    $credentials = @{apiId=$id;apiHash=$hash;setup=$pin}
    $protected = [Security.Cryptography.ProtectedData]::Protect($utf8.GetBytes(($credentials | ConvertTo-Json -Compress)),$null,$scope)
    [IO.File]::WriteAllBytes($path,$protected)
}
$salt=[Security.Cryptography.RandomNumberGenerator]::GetBytes(16)
$iv=[Security.Cryptography.RandomNumberGenerator]::GetBytes(12)
$key=[Security.Cryptography.Rfc2898DeriveBytes]::Pbkdf2([string]$credentials.setup,$salt,300000,[Security.Cryptography.HashAlgorithmName]::SHA256,32)
$gcm=[Security.Cryptography.AesGcm]::new($key,16)
$payload=$utf8.GetBytes((@{apiId=$credentials.apiId;apiHash=$credentials.apiHash}|ConvertTo-Json -Compress))
$tag=[byte[]]::new(16)
$sealed=[byte[]]::new($payload.Length)
try { $gcm.Encrypt($iv,$payload,$sealed,$tag) } finally { $gcm.Dispose() }
$assets = Join-Path $PSScriptRoot '../android/app/src/local/assets'
New-Item -ItemType Directory -Path $assets -Force | Out-Null
[IO.File]::WriteAllBytes((Join-Path $assets 'telegram.hga'),[byte[]]($salt+$iv+$sealed+$tag))
Write-Output 'Application credentials protected for the current Windows user and Android local variant.'
