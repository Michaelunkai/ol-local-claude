function Measure-FolderTree {
    <#
    .SYNOPSIS
    Counts the files and bytes in a folder and lists its most common file extensions.

    .DESCRIPTION
    Read-only. Walks the folder (recursively, unless -NoRecurse is given) and returns one object
    with the file count, the total size in bytes, a human-readable size and the top extensions.

    .PARAMETER Path
    The folder to measure. It must exist.

    .PARAMETER Top
    How many extensions to list. Default is 5.

    .PARAMETER NoRecurse
    Only count files that sit directly inside Path.

    .EXAMPLE
    Measure-FolderTree -Path C:\Projects\demo

    .EXAMPLE
    Measure-FolderTree -Path . -Top 3 -NoRecurse
    #>
    [CmdletBinding()]
    [OutputType([pscustomobject])]
    param(
        [Parameter(Mandatory = $true, Position = 0)]
        [ValidateScript({ Test-Path -LiteralPath $_ -PathType Container })]
        [string]$Path,

        [ValidateRange(1, 100)]
        [int]$Top = 5,

        [switch]$NoRecurse
    )

    process {
        $resolved = (Resolve-Path -LiteralPath $Path).ProviderPath
        $getParams = @{ LiteralPath = $resolved; File = $true; ErrorAction = 'SilentlyContinue' }
        if (-not $NoRecurse) { $getParams['Recurse'] = $true }

        $files = @(Get-ChildItem @getParams)
        $sum = ($files | Measure-Object -Property Length -Sum).Sum
        if ($null -eq $sum) { $sum = 0 }

        $topExt = @($files | Group-Object -Property Extension | Sort-Object -Property Count -Descending |
            Select-Object -First $Top | ForEach-Object {
                $ext = $_.Name
                if ([string]::IsNullOrEmpty($ext)) { $ext = '(none)' }
                [pscustomobject]@{ Extension = $ext; Count = $_.Count }
            })

        [pscustomobject]@{
            Path          = $resolved
            Files         = $files.Count
            Bytes         = [int64]$sum
            Size          = ConvertTo-HumanSize -Bytes ([int64]$sum)
            TopExtensions = $topExt
        }
    }
}
