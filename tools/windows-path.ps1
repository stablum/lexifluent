# Shared by the uv bootstrap and Python tool discovery.
param([string]$Executable)

# Compare expanded paths but keep the user's original spelling and variables.
function Add-LexifluentDirectory([string]$PathValue, [string]$Directory) {
    foreach ($entry in $PathValue.Split(';')) {
        $expanded = [Environment]::ExpandEnvironmentVariables($entry.Trim().Trim('"'))
        if ($expanded.Replace('/', '\').TrimEnd('\') -eq $Directory) { return $PathValue }
    }
    if ($PathValue -and -not $PathValue.EndsWith(';')) { $PathValue += ';' }
    return $PathValue + $Directory
}

# Append one verified tool directory without changing the machine PATH.
function Register-LexifluentDirectory([string]$Directory) {
    $key = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey('Environment')
    try {
        $raw = $key.GetValue('Path', $null, [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
        $kind = [Microsoft.Win32.RegistryValueKind]::ExpandString
        if ($null -ne $raw) {
            $kind = $key.GetValueKind('Path')
            if ($kind -notin 'String', 'ExpandString') { throw 'Unexpected user PATH registry type.' }
        }
        $updated = Add-LexifluentDirectory ([string]$raw) $Directory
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

if ($Executable) {
    $ErrorActionPreference = 'Stop'
    $file = Get-Item -LiteralPath $Executable -ErrorAction Stop
    if ($file.PSIsContainer -or $file.Name -notmatch '^(uv|ffmpeg|ffprobe|mpv|deno)\.exe$' -or
        $file.DirectoryName.Contains(';')) { throw "Invalid tool path: $Executable" }
    Register-LexifluentDirectory $file.DirectoryName
}
