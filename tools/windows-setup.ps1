# Choose Windows components before the installer changes anything.
function Get-LexifluentSetupPaths {
    $envDir = if ($env:UV_PROJECT_ENVIRONMENT) { $env:UV_PROJECT_ENVIRONMENT } else { '.venv' }
    $venv = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($envDir)
    $name = (Split-Path -Leaf $venv) -replace '^\.', ''
    $parent = Split-Path -Parent $venv
    [pscustomobject]@{
        Python = Join-Path $venv 'Scripts\python.exe'
        Engines = Join-Path $parent "$name.install-options.json"
        Windows = Join-Path $parent "$name.windows-setup.json"
    }
}

function Get-LexifluentWindowsSelection($Paths, [switch]$Defaults) {
    # Keep the selections with this app environment across updates.
    if (-not $Defaults -and (Test-Path -LiteralPath $Paths.Windows)) {
        return (Get-Content -LiteralPath $Paths.Windows -Raw | ConvertFrom-Json)
    }
    [pscustomobject]@{ tools = @('uv', 'ffmpeg', 'mpv', 'deno'); shortcut = $true }
}

function Save-LexifluentWindowsSelection($Paths, $Selection) {
    # Publish only a completed installation's choices.
    $tmp = "$($Paths.Windows).$([Guid]::NewGuid().ToString('N')).tmp"
    try {
        [IO.File]::WriteAllText($tmp, ($Selection | ConvertTo-Json))
        if ([IO.File]::Exists($Paths.Windows)) {
            [IO.File]::Replace($tmp, $Paths.Windows, [NullString]::Value)
        } else {
            [IO.File]::Move($tmp, $Paths.Windows)
        }
    } finally {
        [IO.File]::Delete($tmp)
    }
}

function Read-LexifluentSetupKey {
    # Read a single navigation key without echoing it to the terminal.
    [Console]::ReadKey($true).Key
}

function Show-LexifluentSetup($Paths) {
    # Start with current choices and return them only when Install selected is activated.
    $windows = Get-LexifluentWindowsSelection $Paths
    $engines = if (Test-Path -LiteralPath $Paths.Engines) {
        Get-Content -LiteralPath $Paths.Engines -Raw | ConvertFrom-Json
    } elseif (Test-Path -LiteralPath $Paths.Python) {
        $probe = 'from pathlib import Path; import json, sys; from tools.install import installed_options; print(json.dumps(installed_options(Path(sys.executable))._asdict()))'
        $existing = & $Paths.Python -B -c $probe
        if ($LASTEXITCODE -ne 0) { throw 'Could not read the installed Piper and Whisper packages.' }
        $existing | ConvertFrom-Json
    } else {
        @{ piper = $true; whisper = 'none' }
    }

    $whisper = @('none', 'auto', 'cpu', 'cuda')
    $rows = @(
        @{ Name = 'Piper'; Hint = 'Local practice voice'; Value = [int][bool]$engines.piper }
        @{ Name = 'Whisper'; Hint = 'Local audio transcription'; Value = [Math]::Max(0, [array]::IndexOf($whisper, $engines.whisper)); Modes = @('Off', 'Auto', 'CPU', 'CUDA') }
        @{ Name = 'FFmpeg'; Hint = 'Audio and video processing'; Value = [int]('ffmpeg' -in $windows.tools); Tool = 'ffmpeg' }
        @{ Name = 'mpv'; Hint = 'Playback with clickable subtitles'; Value = [int]('mpv' -in $windows.tools); Tool = 'mpv' }
        @{ Name = 'Deno'; Hint = 'YouTube download support'; Value = [int]('deno' -in $windows.tools); Tool = 'deno' }
        @{ Name = 'ZONOS3-Mini'; Hint = 'Local voice, requires C++ Build Tools and Rust'; Value = 0 }
        @{ Name = 'Start menu shortcut'; Hint = 'Register Lexifluent for this Windows user'; Value = [int][bool]$windows.shortcut }
    )
    $pos = 0
    while ($true) {
        Clear-Host
        Write-Host '  Lexifluent Setup' -ForegroundColor Cyan
        Write-Host '  Includes Lexifluent, Python and uv. Select optional components below.'
        Write-Host ''
        for ($i = 0; $i -lt $rows.Count; $i++) {
            $row = $rows[$i]
            $mark = if ($row.Modes) { '[' + $row.Modes[$row.Value] + ']' } elseif ($row.Value) { '[x]' } else { '[ ]' }
            $line = ' {0} {1,-7} {2,-20} {3}' -f $(if ($pos -eq $i) { '>' } else { ' ' }), $mark, $row.Name, $row.Hint
            if ($pos -eq $i) {
                Write-Host $line -ForegroundColor Black -BackgroundColor Cyan
            } else {
                Write-Host $line
            }
        }
        Write-Host ''
        if ($pos -eq $rows.Count) {
            Write-Host ' > Install selected' -ForegroundColor Black -BackgroundColor Cyan
        } else {
            Write-Host '   Install selected' -ForegroundColor Cyan
        }
        Write-Host ''
        Write-Host '  Up/Down Move   Space Toggle   Left/Right Change   Enter Select   Esc Cancel'
        Write-Host '  Off removes Piper or Whisper. Skipped system tools stay installed.'

        $key = (Read-LexifluentSetupKey).ToString()
        switch ($key) {
            'Escape' { return }
            'UpArrow' { $pos = ($pos + $rows.Count) % ($rows.Count + 1) }
            'DownArrow' { $pos = ($pos + 1) % ($rows.Count + 1) }
            default {
                if ($pos -eq $rows.Count) {
                    if ($key -eq 'Enter') {
                        $tools = @('uv') + @($rows | Where-Object { $_.Tool -and $_.Value } | ForEach-Object { $_.Tool })
                        return [pscustomobject]@{
                            piper = [bool]$rows[0].Value
                            whisper = $whisper[$rows[1].Value]
                            zonos = [bool]$rows[5].Value
                            windows = [pscustomobject]@{ tools = $tools; shortcut = [bool]$rows[6].Value }
                        }
                    }
                } elseif ($key -in 'Spacebar', 'Enter', 'LeftArrow', 'RightArrow') {
                    $row = $rows[$pos]
                    $size = if ($row.Modes) { $row.Modes.Count } else { 2 }
                    $step = if ($key -eq 'LeftArrow') { -1 } else { 1 }
                    $row.Value = ($row.Value + $size + $step) % $size
                }
            }
        }
    }
}
