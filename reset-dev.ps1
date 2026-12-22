<#
.SYNOPSIS
Reset HomeFlix configuration and restart the development stack.
.DESCRIPTION
Never removes host folders, NAS volumes, the repository or .env.
-WipeMedia additionally removes ONLY the HomeFlix-managed Docker data volume.
Keep -Storage and -Nas flags consistent with the deployment being tested.
#>
param(
    [switch]$WipeMedia,
    [switch]$Storage,
    [ValidateSet('none','bind','smb','nfs')][string]$Nas = 'none',
    [switch]$NoStart
)
$ErrorActionPreference = 'Stop'
$Project = 'homeflix'
$keys = @('app_state','jellyfin_config','jellyfin_cache','sonarr_config','radarr_config','prowlarr_config','bazarr_config','qbittorrent_config','seerr_config')
if ($WipeMedia) { $keys += 'data' }
$composeArgs = @('compose','-p',$Project,'-f','compose.yaml')
if ($Storage) { $composeArgs += @('-f','compose.storage.yaml') }
switch ($Nas) {
    'bind' { $composeArgs += @('-f','compose.nas.yaml') }
    'smb'  { $composeArgs += @('-f','compose.nas-smb.yaml') }
    'nfs'  { $composeArgs += @('-f','compose.nas-nfs.yaml') }
}
function Invoke-Docker([string[]]$DockerArgs) {
    & docker @DockerArgs
    if ($LASTEXITCODE -ne 0) { throw "Docker command failed (exit $LASTEXITCODE). Reset halted." }
}
Push-Location -LiteralPath $PSScriptRoot
try {
    Invoke-Docker ($composeArgs + @('config','--quiet'))
    Write-Host 'This resets all HomeFlix service accounts, API keys, settings, setup progress and watch history.'
    Write-Host "Compose files: $($composeArgs -join ' ')"
    Write-Host 'Git repository, .env, NAS volumes and host media folders are preserved.'
    if ($WipeMedia) {
        Write-Warning 'The HomeFlix data volume (downloaded media and downloads in Docker storage) will be permanently deleted.'
        $phrase = 'RESET AND DELETE MEDIA'
    } else {
        Write-Host 'The HomeFlix data volume is preserved. Existing media and downloads remain.'
        $phrase = 'RESET'
    }
    $answer = Read-Host "Type $phrase to continue"
    if ($answer -cne $phrase) { Write-Host 'Cancelled. Nothing was changed.'; return }
    Invoke-Docker ($composeArgs + @('down','--remove-orphans'))
    foreach ($key in $keys) {
        $expected = "${Project}_${key}"
        $volumes = & docker volume ls --filter "label=com.docker.compose.project=$Project" --filter "label=com.docker.compose.volume=$key" --format '{{.Name}}'
        if ($LASTEXITCODE -ne 0) { throw 'Could not inspect volumes. Reset halted.' }
        if (@($volumes) -contains $expected) {
            Invoke-Docker @('volume','rm',$expected)
        } else { Write-Host "Absent or not managed by HomeFlix: $expected (skipped)" }
    }
    if (-not $NoStart) {
        Invoke-Docker ($composeArgs + @('up','-d','--build'))
        Invoke-Docker ($composeArgs + @('ps'))
    }
    Write-Host 'Reset complete. Open http://localhost:8080 after starting.'
} finally { Pop-Location }
