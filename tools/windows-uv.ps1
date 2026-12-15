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
        if ($package) {
            $exe = Get-ChildItem -LiteralPath $package.FullName -Recurse -Filter uv.exe -File | Select-Object -First 1
            if ($exe) { return $exe.FullName }
        }
    }
}
