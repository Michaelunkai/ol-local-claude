# __APP_NAME__

PowerShell module `__APP_CLASS__` for Windows PowerShell 5.1 and PowerShell 7 (pwsh).

## Layout

- `__APP_CLASS__/__APP_CLASS__.psd1` - manifest (version, `FunctionsToExport`)
- `__APP_CLASS__/__APP_CLASS__.psm1` - loader: dot-sources Private and Public, exports Public
- `__APP_CLASS__/Public/*.ps1` - one exported advanced function per file (file name = function name)
- `__APP_CLASS__/Private/*.ps1` - internal helpers, not exported
- `tests/__APP_CLASS__.Tests.ps1` - Pester 5 tests

## Use

```powershell
Import-Module __APP_CLASS__
Measure-FolderTree -Path C:\Projects\demo
Remove-OldFile -Path C:\Temp\logs -OlderThanDays 30 -WhatIf
```

## How to extend

1. Add `__APP_CLASS__/Public/Verb-Noun.ps1` with `function Verb-Noun { [CmdletBinding()] param(...) ... }`.
2. Add `'Verb-Noun'` to `FunctionsToExport` in `__APP_CLASS__/__APP_CLASS__.psd1`.
3. Add a `Describe 'Verb-Noun'` block with `It` tests to `tests/__APP_CLASS__.Tests.ps1`.
4. Run `appforge verify` from the project folder.
