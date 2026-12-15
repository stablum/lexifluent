# Install from a Windows checkout, keeping diagnostics even if uv cannot run.
$ErrorActionPreference = 'Stop'
$previousPath = $env:PATH
$previousProtocol = [Net.ServicePointManager]::SecurityProtocol
$log = $null
$stage = 'Open the install log'
$code = 1
Push-Location -LiteralPath $PSScriptRoot
try {
    $logDir = Join-Path $env:LOCALAPPDATA 'lexifluent\logs'
    $null = [IO.Directory]::CreateDirectory($logDir)
    $log = Join-Path $logDir 'install.log'
    $build = [int](Get-ItemPropertyValue 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion' CurrentBuildNumber)
    Set-Content -LiteralPath $log -Encoding UTF8 -Value "$(Get-Date -Format o) | Windows build $build | PowerShell $($PSVersionTable.PSVersion) | $PSScriptRoot"
    Write-Host "Install log: $log"

    $stage = 'Check Windows requirements'
    if ($build -lt 17763 -or -not [Environment]::Is64BitOperatingSystem) {
        throw 'Lexifluent requires 64-bit Windows 10 version 1809 (build 17763) or later.'
    }

    $stage = 'Find or install uv'
    $uvBin = Join-Path ([Environment]::GetFolderPath('UserProfile')) '.local\bin'
    $env:PATH = "$uvBin;$env:PATH"
    if (-not (Get-Command uv.exe -CommandType Application -ErrorAction SilentlyContinue)) {
        Write-Host 'Downloading uv...'
        $uvSetup = Join-Path ([IO.Path]::GetTempPath()) "lexifluent-uv-$([guid]::NewGuid()).ps1"
        $previousInstallDir = $env:UV_UNMANAGED_INSTALL
        try {
            # Windows PowerShell 5.1 on some Windows 10 installations defaults to TLS 1.0.
            if ($PSVersionTable.PSEdition -eq 'Desktop' -and $previousProtocol -ne [Net.SecurityProtocolType]::SystemDefault) {
                [Net.ServicePointManager]::SecurityProtocol = $previousProtocol -bor [Net.SecurityProtocolType]::Tls12
            }
            Invoke-WebRequest -UseBasicParsing 'https://astral.sh/uv/0.13.13/install.ps1' -OutFile $uvSetup -TimeoutSec 120
            $env:UV_UNMANAGED_INSTALL = $uvBin
            & $uvSetup *>&1 | ForEach-Object {
                Write-Host $_
                Add-Content -LiteralPath $log -Encoding UTF8 -Value $_.ToString()
            }
        } finally {
            $env:UV_UNMANAGED_INSTALL = $previousInstallDir
            Remove-Item -LiteralPath $uvSetup -ErrorAction SilentlyContinue
        }
    }
    $uv = (Get-Command uv.exe -CommandType Application).Source
    $stage = 'Verify uv'
    $version = & $uv --version
    if ($LASTEXITCODE -ne 0) { throw "Cannot run $uv. Exit code $LASTEXITCODE." }
    Write-Host "$version ($uv)"
    Add-Content -LiteralPath $log -Encoding UTF8 -Value "$version ($uv)"
    if ($uv -eq (Join-Path $uvBin 'uv.exe')) {
        $stage = 'Configure uv on the Windows user PATH'
        . (Join-Path $PSScriptRoot 'tools\windows-uv.ps1')
        Register-LexifluentUv $uvBin
        Write-Host 'uv is on your user PATH. Reopen any existing terminals to use it.'
    }
    if ($args.Count -eq 1 -and $args[0] -eq '--uv-only') { exit 0 }

    $stage = 'Install Python and Lexifluent'
    # uv writes progress to stderr even on success. Use its exit code on PowerShell 5.1.
    & {
        $ErrorActionPreference = 'Continue'
        $PSNativeCommandUseErrorActionPreference = $false
        & $uv run --no-project --python 3.14 python -m tools.install --desktop @args 2>&1
    } @args | ForEach-Object {
        Write-Host $_
        Add-Content -LiteralPath $log -Encoding UTF8 -Value $_.ToString()
    }
    $code = $LASTEXITCODE
    if ($code -ne 0) { throw "The installer exited with code $code." }
} catch {
    $message = "${stage}: $($_.Exception.Message)"
    Write-Host $message -ForegroundColor Red
    if ($log) {
        Add-Content -LiteralPath $log -Encoding UTF8 -Value $message -ErrorAction Continue
        Write-Host "See $log"
    }
    if (-not $code) { $code = 1 }
} finally {
    $env:PATH = $previousPath
    [Net.ServicePointManager]::SecurityProtocol = $previousProtocol
    Pop-Location
}
exit $code
