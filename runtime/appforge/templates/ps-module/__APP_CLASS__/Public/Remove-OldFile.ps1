function Remove-OldFile {
    <#
    .SYNOPSIS
    Deletes the files directly inside a folder that were last written more than N days ago.

    .DESCRIPTION
    Destructive. Only files whose LastWriteTime is older than -OlderThanDays are removed.
    Supports -WhatIf (show what would happen, delete nothing) and -Confirm.
    Returns one object for each file that was removed.

    .PARAMETER Path
    The folder to clean. It must exist. Subfolders are not touched.

    .PARAMETER OlderThanDays
    Files older than this many days are removed (1 to 36500).

    .EXAMPLE
    Remove-OldFile -Path C:\Temp\logs -OlderThanDays 30 -WhatIf

    .EXAMPLE
    Remove-OldFile -Path C:\Temp\logs -OlderThanDays 30 -Confirm:$false
    #>
    [CmdletBinding(SupportsShouldProcess = $true, ConfirmImpact = 'High')]
    [OutputType([pscustomobject])]
    param(
        [Parameter(Mandatory = $true, Position = 0)]
        [ValidateScript({ Test-Path -LiteralPath $_ -PathType Container })]
        [string]$Path,

        [Parameter(Mandatory = $true)]
        [ValidateRange(1, 36500)]
        [int]$OlderThanDays
    )

    process {
        $cutoff = (Get-Date).AddDays(-$OlderThanDays)
        $old = @(Get-ChildItem -LiteralPath $Path -File | Where-Object { $_.LastWriteTime -lt $cutoff })

        foreach ($file in $old) {
            if ($PSCmdlet.ShouldProcess($file.FullName, 'Remove old file')) {
                Remove-Item -LiteralPath $file.FullName -Force
                [pscustomobject]@{
                    Removed       = $file.FullName
                    LastWriteTime = $file.LastWriteTime
                }
            }
        }
    }
}
