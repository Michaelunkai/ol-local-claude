function ConvertTo-HumanSize {
    # Private helper: formats a byte count such as 1536 as '1.5 KB'.
    [CmdletBinding()]
    [OutputType([string])]
    param(
        [Parameter(Mandatory = $true)]
        [int64]$Bytes
    )

    $units = @('B', 'KB', 'MB', 'GB', 'TB')
    $size = [double]$Bytes
    $i = 0
    while ($size -ge 1024 -and $i -lt ($units.Count - 1)) {
        $size = $size / 1024
        $i++
    }
    '{0:N1} {1}' -f $size, $units[$i]
}
