# Install from a Windows checkout and register the Start menu shortcut.
$ErrorActionPreference = 'Stop'
$previousPath = $env:PATH
Push-Location -LiteralPath $PSScriptRoot
try {
    $uvBin = Join-Path ([Environment]::GetFolderPath('UserProfile')) '.local\bin'
    $env:PATH = "$uvBin;$env:PATH"
    if (-not (Get-Command uv -CommandType Application -ErrorAction SilentlyContinue)) {
        $uvSetup = Join-Path ([IO.Path]::GetTempPath()) "lexifluent-uv-$([guid]::NewGuid()).ps1"
        $previousInstallDir = $env:UV_UNMANAGED_INSTALL
        try {
            Invoke-WebRequest -UseBasicParsing 'https://astral.sh/uv/0.13.13/install.ps1' -OutFile $uvSetup
            $env:UV_UNMANAGED_INSTALL = $uvBin
            & $uvSetup
        } finally {
            $env:UV_UNMANAGED_INSTALL = $previousInstallDir
            if (Test-Path -LiteralPath $uvSetup) { Remove-Item -LiteralPath $uvSetup }
        }
    }

    & uv run --no-project --python 3.14 python -m tools.install --desktop @args
    exit $LASTEXITCODE
} finally {
    $env:PATH = $previousPath
    Pop-Location
}
