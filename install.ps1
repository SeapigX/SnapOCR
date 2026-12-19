param(
    [switch]$LoginStart,
    [switch]$Explorer,
    [switch]$Unregister
)
$ErrorActionPreference='Stop'
$dir=Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'Programs\SnapOCR'
$exe=Join-Path $dir 'SnapOCR.exe'
$source=Join-Path $PSScriptRoot 'dist\SnapOCR'
$shortcut=Join-Path ([Environment]::GetFolderPath('Programs')) 'SnapOCR.lnk'
$run='HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
$verb='HKCU:\Software\Classes\SystemFileAssociations\image\shell\SnapOCR'
$line='"' + $exe + '" --startup'
$imageLine='"' + $exe + '" --image "%1"'
$shell=New-Object -ComObject WScript.Shell
if ($Unregister) {
    if ((Test-Path $shortcut) -and ($shell.CreateShortcut($shortcut).TargetPath -eq $exe)) {
        Remove-Item -LiteralPath $shortcut
    }
    if ((Get-ItemProperty $run -Name SnapOCR -ErrorAction SilentlyContinue).SnapOCR -eq $line) {
        Remove-ItemProperty -LiteralPath $run -Name SnapOCR
    }
    if ((Test-Path "$verb\command") -and ((Get-Item "$verb\command").GetValue('') -eq $imageLine)) {
        Remove-Item -LiteralPath "$verb\command"
        if ((Get-Item $verb).SubKeyCount -eq 0) { Remove-Item -LiteralPath $verb }
    }
    Write-Output "Removed SnapOCR integration. Application files remain in $dir"
    return
}
if (-not (Test-Path (Join-Path $source 'SnapOCR.exe'))) { throw 'Please run build.cmd first.' }
if (Get-Process SnapOCR -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $exe }) {
    throw 'Exit SnapOCR from the tray before installing.'
}
if ((Test-Path $dir) -and ((Get-Item $dir).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
    throw 'Unexpected install path.'
}
if ((Test-Path $shortcut) -and ($shell.CreateShortcut($shortcut).TargetPath -ne $exe)) {
    throw 'Start menu shortcut is already used by another application.'
}
New-Item -ItemType Directory -Path $dir -Force | Out-Null
Get-ChildItem -LiteralPath $source -Force | Copy-Item -Destination $dir -Recurse -Force
$link=$shell.CreateShortcut($shortcut)
$link.TargetPath=$exe
$link.WorkingDirectory=$dir
$link.IconLocation="$exe,0"
$link.Description='SnapOCR - Local screen text recognition'
$link.Save()
if ($LoginStart) {
    New-ItemProperty -Path $run -Name SnapOCR -Value $line -PropertyType String -Force | Out-Null
}
if ($Explorer) {
    New-Item -Path "$verb\command" -Force | Out-Null
    Set-Item -LiteralPath $verb -Value '用拾字识别文字'
    New-ItemProperty -Path $verb -Name Icon -Value ('"'+$exe+'",0') -PropertyType String -Force | Out-Null
    Set-Item -LiteralPath "$verb\command" -Value $imageLine
}
Write-Output "Installed $exe"
