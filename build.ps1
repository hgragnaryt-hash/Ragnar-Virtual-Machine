<#
 Build script for Ragnar Virtual Machine (RVM)
 Runs PyInstaller and (if Inno Setup is available) compiles the Windows installer.
#>
param(
    [switch]$SkipInstaller
)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
Push-Location $root
try {
    Write-Host "[1/4] Gerando icone..."
    py "$root\build\make_icon.py"

    Write-Host "[2/4] Compilando EXE com PyInstaller..."
    py -m PyInstaller --noconfirm --clean "$root\RagnarVM.spec"

    if (-not $SkipInstaller) {
        $iscc = 'C:\Program Files (x86)\Inno Setup 6\ISCC.exe'
        if (Test-Path $iscc) {
            Write-Host "[3/4] Gerando instalador..."
            & $iscc "$root\installer\RagnarVM.iss"
        } else {
            Write-Warning "Inno Setup nao encontrado; instalador nao gerado."
        }
    }

    Write-Host "[4/4] Concluido."
    Get-ChildItem "$root\output" -ErrorAction SilentlyContinue | Select-Object Name, Length
} finally {
    Pop-Location
}
