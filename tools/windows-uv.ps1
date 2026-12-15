# Avoid a second bootstrap copy when a package manager's PATH entry is missing.
function Find-LexifluentUv {
    $folders = @(
        "$env:USERPROFILE\scoop\shims", "$env:ProgramData\scoop\shims",
        "$env:ProgramData\chocolatey\bin", "$env:LOCALAPPDATA\Microsoft\WinGet\Links",
        "$env:ProgramFiles\uv", "$env:USERPROFILE\.cargo\bin"
    )
    foreach ($root in @($env:SCOOP, $env:SCOOP_GLOBAL)) {
        if ($root) { $folders += Join-Path $root 'shims' }
    }
    foreach ($folder in $folders) {
        $exe = Join-Path $folder 'uv.exe'
        if (Test-Path -LiteralPath $exe -PathType Leaf) { return $exe }
    }
    foreach ($root in @("$env:LOCALAPPDATA\Microsoft\WinGet", "$env:ProgramFiles\WinGet")) {
        $package = Get-ChildItem -LiteralPath "$root\Packages" -Filter 'astral-sh.uv_*' -Directory -ErrorAction SilentlyContinue |
            Select-Object -First 1
        if ($package) { return $package.FullName }
    }
}

# Compare expanded paths but keep the user's original spelling and variables.
function Add-LexifluentUvDirectory([string]$PathValue, [string]$Directory) {
    foreach ($entry in $PathValue.Split(';')) {
        $expanded = [Environment]::ExpandEnvironmentVariables($entry.Trim().Trim('"'))
        if ($expanded.Replace('/', '\').TrimEnd('\') -eq $Directory) { return $PathValue }
    }
    if ($PathValue -and -not $PathValue.EndsWith(';')) { $PathValue += ';' }
    return $PathValue + $Directory
}

# Persist only the installer-owned directory, including on repairs of older installs.
function Register-LexifluentUv([string]$Directory) {
    $key = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey('Environment')
    try {
        $raw = $key.GetValue('Path', $null, [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
        $kind = [Microsoft.Win32.RegistryValueKind]::ExpandString
        if ($null -ne $raw) {
            $kind = $key.GetValueKind('Path')
            if ($kind -notin 'String', 'ExpandString') { throw 'Unexpected user PATH registry type.' }
        }
        $updated = Add-LexifluentUvDirectory ([string]$raw) $Directory
        if ($updated -eq $raw) { return }
        $key.SetValue('Path', $updated, $kind)
    } finally {
        $key.Dispose()
    }

    # Notify Explorer so new apps inherit the change without restarting Windows.
    try {
        if (-not ('Lexifluent.EnvironmentChange' -as [type])) {
            Add-Type -Namespace Lexifluent -Name EnvironmentChange -MemberDefinition @'
[System.Runtime.InteropServices.DllImport("user32.dll", CharSet = System.Runtime.InteropServices.CharSet.Unicode)]
public static extern System.IntPtr SendMessageTimeout(System.IntPtr hwnd, uint msg, System.UIntPtr wParam,
    string lParam, uint flags, uint timeout, System.IntPtr result);
'@
        }
        # HWND_BROADCAST, WM_SETTINGCHANGE, SMTO_ABORTIFHUNG
        $sent = [Lexifluent.EnvironmentChange]::SendMessageTimeout(
            [IntPtr]0xffff, 0x1a, [UIntPtr]::Zero, 'Environment', 2, 2000, [IntPtr]::Zero)
        if ($sent -eq [IntPtr]::Zero) { throw 'Notification timed out.' }
    } catch {
        Write-Warning 'User PATH saved. Sign out and back in to refresh it.'
    }
}
