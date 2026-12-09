BeforeAll {
    $manifest = Join-Path -Path $PSScriptRoot -ChildPath '..\__APP_CLASS__\__APP_CLASS__.psd1'
    Import-Module -Name $manifest -Force
}

Describe 'Measure-FolderTree' {
    BeforeAll {
        $script:work = Join-Path -Path ([System.IO.Path]::GetTempPath()) -ChildPath ('mft-' + [guid]::NewGuid().ToString('N'))
        $sub = Join-Path -Path $script:work -ChildPath 'sub'
        New-Item -ItemType Directory -Path $sub -Force | Out-Null
        [System.IO.File]::WriteAllText((Join-Path $script:work 'a.txt'), ('x' * 100))
        [System.IO.File]::WriteAllText((Join-Path $script:work 'b.txt'), ('y' * 50))
        [System.IO.File]::WriteAllText((Join-Path $sub 'c.log'), 'z')
    }

    AfterAll {
        Remove-Item -LiteralPath $script:work -Recurse -Force -ErrorAction SilentlyContinue
    }

    It 'counts every file recursively by default' {
        (Measure-FolderTree -Path $script:work).Files | Should -Be 3
    }

    It 'sums the bytes of all files' {
        (Measure-FolderTree -Path $script:work).Bytes | Should -Be 151
    }

    It 'counts only top-level files with -NoRecurse' {
        (Measure-FolderTree -Path $script:work -NoRecurse).Files | Should -Be 2
    }

    It 'lists the most common extension first' {
        $r = Measure-FolderTree -Path $script:work
        $r.TopExtensions[0].Extension | Should -Be '.txt'
        $r.TopExtensions[0].Count | Should -Be 2
    }

    It 'throws when the folder does not exist' {
        { Measure-FolderTree -Path (Join-Path $script:work 'missing') } | Should -Throw
    }

    It 'formats sizes through the private helper' {
        InModuleScope '__APP_CLASS__' {
            ConvertTo-HumanSize -Bytes 1536 | Should -Be '1.5 KB'
        }
    }
}

Describe 'Remove-OldFile' {
    BeforeEach {
        $script:dir = Join-Path -Path ([System.IO.Path]::GetTempPath()) -ChildPath ('rof-' + [guid]::NewGuid().ToString('N'))
        New-Item -ItemType Directory -Path $script:dir -Force | Out-Null
        $script:old = Join-Path $script:dir 'old.tmp'
        $script:new = Join-Path $script:dir 'new.tmp'
        [System.IO.File]::WriteAllText($script:old, 'old')
        [System.IO.File]::WriteAllText($script:new, 'new')
        (Get-Item -LiteralPath $script:old).LastWriteTime = (Get-Date).AddDays(-100)
    }

    AfterEach {
        Remove-Item -LiteralPath $script:dir -Recurse -Force -ErrorAction SilentlyContinue
    }

    It 'deletes nothing with -WhatIf' {
        Remove-OldFile -Path $script:dir -OlderThanDays 30 -WhatIf
        Test-Path -LiteralPath $script:old | Should -Be $true
    }

    It 'removes only files older than the cutoff' {
        $removed = @(Remove-OldFile -Path $script:dir -OlderThanDays 30 -Confirm:$false)
        $removed.Count | Should -Be 1
        Test-Path -LiteralPath $script:old | Should -Be $false
        Test-Path -LiteralPath $script:new | Should -Be $true
    }
}
