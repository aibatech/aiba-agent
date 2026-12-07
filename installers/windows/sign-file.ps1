param([Parameter(Mandatory=$true)][string]$Artifact)
$ErrorActionPreference = 'Stop'
$thumbprint = $env:AIBA_WINDOWS_CERT_THUMBPRINT.Replace(' ', '')
if ($thumbprint -notmatch '^[A-Fa-f0-9]{40}$' -or $env:AIBA_TIMESTAMP_URL -notmatch '^https://') { throw 'Owner certificate and HTTPS timestamp service required' }
$certificate = Get-Item "Cert:\CurrentUser\My\$thumbprint"
if (-not $certificate.HasPrivateKey) { throw 'Owner-managed private key unavailable' }
$tool = Get-Command signtool.exe -ErrorAction Stop
& $tool.Source sign /sha1 $thumbprint /s My /fd SHA256 /tr $env:AIBA_TIMESTAMP_URL /td SHA256 $Artifact
if ($LASTEXITCODE -ne 0) { throw 'Authenticode signing failed' }
& $tool.Source verify /pa /all /v $Artifact
if ($LASTEXITCODE -ne 0) { throw 'Authenticode verification failed' }
$signature = Get-AuthenticodeSignature $Artifact
if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Thumbprint -ne $thumbprint) { throw 'Unexpected publisher certificate' }
@{ artifact = (Split-Path $Artifact -Leaf); sha256 = (Get-FileHash $Artifact -Algorithm SHA256).Hash.ToLowerInvariant(); status = 'Valid'; certificate_thumbprint = $thumbprint } | ConvertTo-Json | Set-Content "$Artifact.authenticode.json" -Encoding utf8
