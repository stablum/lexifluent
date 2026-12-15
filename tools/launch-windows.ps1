param([switch] $Detach)

# Keep the diagnostics outside Python so a missing interpreter or Qt crash is visible.
$ErrorActionPreference = 'Stop'
if ($Detach) {
    # Pass literal arguments (e.g. --out-dir 'C:\My Videos') to a process with no console.
    $tokens = @($PSCommandPath) + $args
    $literals = $tokens | ForEach-Object {
        "'" + [Management.Automation.Language.CodeGeneration]::EscapeSingleQuotedStringContent($_) + "'"
    }
    $command = "& $($literals -join ' '); exit `$LASTEXITCODE"
    $encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($command))
    $info = [Diagnostics.ProcessStartInfo]::new(
        (Join-Path $PSHOME 'powershell.exe'),
        "-NoProfile -NonInteractive -ExecutionPolicy Bypass -EncodedCommand $encoded"
    )
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    [Diagnostics.Process]::Start($info).Dispose()
    exit 0
}

$log = $null
$pendingLog = $null
$code = 1
$check = $args -contains '--check-startup'
try {
    $logDir = Join-Path $env:LOCALAPPDATA 'lexifluent\logs'
    $null = [IO.Directory]::CreateDirectory($logDir)
    $log = Join-Path $logDir 'startup.log'
    $pendingLog = Join-Path $logDir "startup-$([guid]::NewGuid()).log"
    $venv = $args[0]
    $appArgs = @($args | Select-Object -Skip 1)
    $python = Join-Path $venv 'Scripts\python.exe'
    Set-Content -LiteralPath $pendingLog -Encoding UTF8 -Value "$(Get-Date -Format o) | $python"
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
        throw "The managed Python interpreter is missing. Run install.cmd again from the Lexifluent folder."
    }

    Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
    $env:LEXIFLUENT_WINDOWS_LAUNCHER = '1'
    $env:QT_FORCE_STDERR_LOGGING = '1'
    $env:PYTHONIOENCODING = 'utf-8'
    [Console]::OutputEncoding = [Text.UTF8Encoding]::new()
    & {
        $ErrorActionPreference = 'Continue'
        $PSNativeCommandUseErrorActionPreference = $false
        & $python -X faulthandler -m tools.desktop $venv @appArgs 2>&1
    } | ForEach-Object {
        Add-Content -LiteralPath $pendingLog -Encoding UTF8 -Value $_.ToString()
        if ($check) { Write-Host $_ }
    }
    $code = $LASTEXITCODE
    if ($code -ne 0) { throw ('Python exited with code 0x{0:X8}.' -f $code) }
} catch {
    $message = $_.Exception.Message
    if ($pendingLog) {
        try {
            Add-Content -LiteralPath $pendingLog -Encoding UTF8 -Value $message
            Move-Item -LiteralPath $pendingLog -Destination $log -Force
        } catch {
            # Keep the individual log if another launcher has the shared file open.
            $log = $pendingLog
            $pendingLog = $null
        }
    }
    if ($log) { $message += "`n`nStartup log: $log" }
    if ($check) {
        Write-Host $message -ForegroundColor Red
    } else {
        Add-Type -AssemblyName System.Windows.Forms
        $null = [Windows.Forms.MessageBox]::Show($message, 'Could not open Lexifluent', 'OK', 'Error')
    }
    if (-not $code) { $code = 1 }
} finally {
    if ($pendingLog) { Remove-Item -LiteralPath $pendingLog -ErrorAction SilentlyContinue }
}
exit $code
