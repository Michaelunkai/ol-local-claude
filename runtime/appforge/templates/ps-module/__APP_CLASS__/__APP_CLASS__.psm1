#Requires -Version 5.1
# Module loader: dot-sources Private/ and Public/, then exports only the Public functions.
Set-StrictMode -Version Latest

$privateDir = Join-Path -Path $PSScriptRoot -ChildPath 'Private'
$publicDir  = Join-Path -Path $PSScriptRoot -ChildPath 'Public'

$privateFiles = @(Get-ChildItem -Path $privateDir -Filter '*.ps1' -File -ErrorAction SilentlyContinue)
$publicFiles  = @(Get-ChildItem -Path $publicDir -Filter '*.ps1' -File -ErrorAction SilentlyContinue)

foreach ($file in @($privateFiles + $publicFiles)) {
    . $file.FullName
}

Export-ModuleMember -Function @($publicFiles | ForEach-Object { $_.BaseName })
