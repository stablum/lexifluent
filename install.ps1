# Install Lexifluent on Windows, keeping diagnostics even if uv cannot run.

# Clone the project when this script has no checkout around it, e.g. `irm <url> | iex`.
# Lexifluent updates itself through Git, so the clone stays as the installation folder.
function Install-LexifluentClone {
    $ErrorActionPreference = 'Stop'
    $dir = $env:LEXIFLUENT_DIR
    if (-not $dir) { $dir = Join-Path ([Environment]::GetFolderPath('UserProfile')) 'lexifluent' }
    $setup = Join-Path $dir 'install.ps1'
    $options = $args
    # Offer the components at once, since the new user has no checkout with install-tools.cmd yet.
    if (-not $options -and -not [Console]::IsInputRedirected) { $options = @('--component-menu') }
    $previousPath = $env:PATH
    try {
        foreach ($attempt in 1, 2) {
            # A new Git is only on the saved PATH, not on the one this terminal started with.
            $saved = 'Machine', 'User' | ForEach-Object { [Environment]::GetEnvironmentVariable('Path', $_) }
            $env:PATH = (@($previousPath) + $saved) -join ';'
            if (Get-Command git.exe -CommandType Application -ErrorAction SilentlyContinue) { break }
            $manual = 'install Git from https://git-scm.com/downloads/win and run this again.'
            if ($attempt -eq 2) { throw "Git was not installed. Run this again and choose Yes when Windows asks for permission, or $manual" }
            if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { throw "Git and WinGet are missing. Please $manual" }
            # Git's own installer requests administrator rights. Nothing else here needs them.
            Write-Host 'Installing Git with WinGet. Choose Yes when Windows asks for permission.' -ForegroundColor Cyan
            Write-Host 'If you see no question, click the flashing icon in the taskbar.'
            winget install --source winget --exact --id Git.Git
        }
        if (Test-Path -LiteralPath (Join-Path $dir '.git')) {
            Write-Host "Updating Lexifluent in $dir"
            git -C $dir pull --ff-only
            if ($LASTEXITCODE -ne 0) { Write-Host 'Could not update it. Continuing with the version already there.' }
        } elseif (-not (Test-Path -LiteralPath $setup)) {
            Write-Host "Downloading Lexifluent to $dir"
            git clone https://github.com/stablum/lexifluent.git $dir
        }
        if (-not (Test-Path -LiteralPath $setup)) {
            if (-not (Test-Path -LiteralPath (Join-Path $dir '.git'))) { throw "Could not download Lexifluent to $dir. See the Git message above." }
            throw "$setup is missing. If your antivirus removed it, restore it from the antivirus history and run this again."
        }
        # A new process works under any script execution policy and leaves this terminal open.
        & "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File $setup @options
    } catch {
        Write-Host $_.Exception.Message -ForegroundColor Red
        $global:LASTEXITCODE = 1
    } finally {
        $env:PATH = $previousPath
    }
}

if (-not $PSScriptRoot -or -not (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'tools\windows-setup.ps1'))) {
    Install-LexifluentClone @args
    if ($PSCommandPath) { exit $LASTEXITCODE }
    return  # Without a script file, exit would close the user's terminal.
}

$ErrorActionPreference = 'Stop'
$previousPath = $env:PATH
$previousProtocol = [Net.ServicePointManager]::SecurityProtocol
$log = $null
$stage = 'Select setup components'
$code = 1
Push-Location -LiteralPath $PSScriptRoot
try {
    . (Join-Path $PSScriptRoot 'tools\windows-setup.ps1')
    $paths = Get-LexifluentSetupPaths
    $menu = $args -contains '--component-menu'
    $windows = $null
    $selection = $null
    if ($menu) {
        $selection = Show-LexifluentSetup $paths
        if ($null -eq $selection) { exit 0 }
        $windows = $selection.windows
    } elseif ($args -contains '--refresh-tools') {
        $windows = Get-LexifluentWindowsSelection $paths
    } elseif ($args -contains '--install-tools') {
        $windows = Get-LexifluentWindowsSelection $paths -Defaults
    }

    $stage = 'Open the install log'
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
    . (Join-Path $PSScriptRoot 'tools\windows-uv.ps1')
    $uvBin = Join-Path ([Environment]::GetFolderPath('UserProfile')) '.local\bin'
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    $machinePath = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $env:PATH = "$env:PATH;$userPath;$machinePath;$uvBin"
    $uvVersion = '0.13.13'
    $receipt = Join-Path $env:LOCALAPPDATA 'lexifluent\uv.sha256'
    $existing = Get-LexifluentUv -ErrorAction SilentlyContinue
    $other = $null
    $refreshLocal = $false
    # Never replace an unrelated standalone uv merely because it uses the same folder.
    if ($windows -and $existing -and $existing.Source -eq (Join-Path $uvBin 'uv.exe') -and
        (Test-Path -LiteralPath $receipt) -and
        (Get-Content -LiteralPath $receipt -Raw).Trim() -eq (Get-FileHash -LiteralPath $existing.Source).Hash) {
        $current = & $existing.Source --version
        $refreshLocal = $current -match '^uv ([0-9.]+)' -and [version]$Matches[1] -lt [version]$uvVersion
    }
    if (-not $existing) {
        $other = Find-LexifluentUv
        if ($other) {
            $env:PATH += ';' + (Split-Path -Parent $other)
            $existing = Get-LexifluentUv
        }
    }
    if (-not $existing -or $refreshLocal) {
        Write-Host 'Downloading uv...'
        $uvSetup = Join-Path ([IO.Path]::GetTempPath()) "lexifluent-uv-$([guid]::NewGuid()).ps1"
        $previousInstallDir = $env:UV_UNMANAGED_INSTALL
        try {
            # Windows PowerShell 5.1 on some Windows 10 installations defaults to TLS 1.0.
            if ($PSVersionTable.PSEdition -eq 'Desktop' -and $previousProtocol -ne [Net.SecurityProtocolType]::SystemDefault) {
                [Net.ServicePointManager]::SecurityProtocol = $previousProtocol -bor [Net.SecurityProtocolType]::Tls12
            }
            Invoke-WebRequest -UseBasicParsing "https://astral.sh/uv/$uvVersion/install.ps1" -OutFile $uvSetup -TimeoutSec 120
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
    $uv = (Get-LexifluentUv).Source
    $stage = 'Verify uv'
    $version = & $uv --version
    if ($LASTEXITCODE -ne 0) { throw "Cannot run $uv. Exit code $LASTEXITCODE." }
    Write-Host "$version ($uv)"
    Add-Content -LiteralPath $log -Encoding UTF8 -Value "$version ($uv)"
    if ((-not $existing -or $refreshLocal) -and $uv -eq (Join-Path $uvBin 'uv.exe')) {
        Set-Content -LiteralPath $receipt -Encoding ASCII -Value (Get-FileHash -LiteralPath $uv).Hash
    }
    if ($other -or $uv -eq (Join-Path $uvBin 'uv.exe')) {
        $stage = 'Configure uv on the Windows user PATH'
        & (Join-Path $PSScriptRoot 'tools\windows-path.ps1') -Executable $uv
        Write-Host 'uv is on your user PATH. Reopen any existing terminals to use it.'
    }
    if ($args.Count -eq 1 -and $args[0] -eq '--uv-only') { exit 0 }

    $stage = 'Install Python and Lexifluent'
    $options = @($args | Where-Object { $_ -notin '--install-tools', '--component-menu', '--refresh-tools' })
    $shortcut = if ($windows -and -not $windows.shortcut) { '--no-desktop' } else { '--desktop' }
    if ($selection) {
        $piper = if ($selection.piper) { '--piper' } else { '--no-piper' }
        $options += @($piper, '--whisper', $selection.whisper)
    }
    # uv writes progress to stderr even on success. Use its exit code on PowerShell 5.1.
    & {
        $ErrorActionPreference = 'Continue'
        $PSNativeCommandUseErrorActionPreference = $false
        & $uv run --no-project --python 3.14 python -m tools.install $shortcut @args 2>&1
    } @options | ForEach-Object {
        Write-Host $_
        Add-Content -LiteralPath $log -Encoding UTF8 -Value $_.ToString()
    }
    $code = $LASTEXITCODE
    if ($code -ne 0) { throw "The installer exited with code $code." }
    if ($windows.tools) {
        # Release uv.exe before its package manager attempts to replace it.
        $stage = 'Install or update Windows tools'
        $tools = @($windows.tools)
        & {
            $ErrorActionPreference = 'Continue'
            $PSNativeCommandUseErrorActionPreference = $false
            & $paths.Python -m lexifluent.windows_tools @tools 2>&1
        } | ForEach-Object {
            Write-Host $_
            Add-Content -LiteralPath $log -Encoding UTF8 -Value $_.ToString()
        }
        $code = $LASTEXITCODE
        if ($code -ne 0) { throw "Video tools setup failed with code $code. Retry with install-tools.cmd." }
    }
    if ($selection.zonos) {
        $stage = 'Install ZONOS3-Mini'
        & $paths.Python -m lexifluent.zonos_install
        $code = $LASTEXITCODE
        if ($code -ne 0) { throw "ZONOS3-Mini setup failed with code $code." }
    }
    if ($selection) {
        $stage = 'Save selected Windows components'
        Save-LexifluentWindowsSelection $paths $selection.windows
        Write-Host ''
        $start = if ($windows.shortcut) { 'lexifluent from the desktop or Start menu' } else { Join-Path $PSScriptRoot 'launch.cmd' }
        Write-Host "Selected components are ready. Open $start." -ForegroundColor Cyan
        Write-Host 'Press any key to finish.'
        $null = Read-LexifluentSetupKey
    }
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
