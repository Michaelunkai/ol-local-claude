@{
    RootModule        = '__APP_CLASS__.psm1'
    ModuleVersion     = '0.1.0'
    GUID              = '6f1c2a4e-3b7d-4e8a-9c21-5d0b7e4f8a13'
    Author            = 'appforge'
    CompanyName       = 'appforge'
    Copyright         = 'Copyright (c) appforge. All rights reserved.'
    Description       = '__APP_NAME__ - PowerShell module for Windows PowerShell 5.1 and PowerShell 7.'
    PowerShellVersion = '5.1'
    FunctionsToExport = @('Measure-FolderTree', 'Remove-OldFile')
    CmdletsToExport   = @()
    VariablesToExport = @()
    AliasesToExport   = @()
    PrivateData       = @{
        PSData = @{
            Tags = @('appforge', 'powershell', 'module')
        }
    }
}
