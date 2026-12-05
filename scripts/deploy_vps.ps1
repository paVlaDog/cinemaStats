$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
$archive = Join-Path ([System.IO.Path]::GetTempPath()) ('cinemastats-' + [guid]::NewGuid().ToString('N') + '.tar')
$publicFiles = @('index.html', 'styles.css', 'app.js', 'translations.js', 'data.js', 'favicon.svg', 'assets/poster-placeholder.svg')
try {
    & tar -cf $archive -C $projectRoot @publicFiles
    if ($LASTEXITCODE -ne 0) { throw 'Cannot package public site files' }
    & ssh -o BatchMode=yes neu-vps 'mkdir -p /home/claude/cinemastats-deploy'
    if ($LASTEXITCODE -ne 0) { throw 'Cannot prepare server staging directory' }
    & scp $archive 'neu-vps:/home/claude/cinemastats-deploy/site.tar'
    if ($LASTEXITCODE -ne 0) { throw 'Cannot upload public site files' }
    & scp (Join-Path $PSScriptRoot 'hosting/setup.sh') (Join-Path $PSScriptRoot 'hosting/activate.sh') (Join-Path $PSScriptRoot 'hosting/setup_https.sh') (Join-Path $PSScriptRoot 'hosting/nginx.conf') (Join-Path $PSScriptRoot 'hosting/nginx-https.conf') 'neu-vps:/home/claude/cinemastats-deploy/'
    if ($LASTEXITCODE -ne 0) { throw 'Cannot upload hosting configuration' }
    & ssh -o BatchMode=yes neu-vps 'bash /home/claude/cinemastats-deploy/activate.sh'
    if ($LASTEXITCODE -eq 2) { Write-Output 'Files uploaded. An administrator must run the displayed setup command once.' }
    elseif ($LASTEXITCODE -ne 0) { throw 'Cannot activate site release' }
} finally {
    if (Test-Path -LiteralPath $archive) { Remove-Item -LiteralPath $archive }
}
