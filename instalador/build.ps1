<#
Gera em dist\:
  Tradutor-de-Legendas-<versão>-instalador.exe  (precisa do Inno Setup 6)
  Tradutor-de-Legendas-<versão>-portatil.zip

Quem instala não precisa de Python. O Ollama e o modelo de tradução não vão junto (são
vários GB): o próprio programa oferece instalar o Ollama e baixar o modelo na primeira vez.

Uso, na pasta do projeto:
  powershell -ExecutionPolicy Bypass -File instalador\build.ps1
#>
param(
    [string]$Python = "",
    [switch]$SemInstalador
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
if (-not $Python) {
    $Python = if (Test-Path ".venv\Scripts\python.exe") { ".venv\Scripts\python.exe" } else { "python" }
}

function Invoke-Native {
    param([string]$Exe, [string[]]$Arguments)
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Falhou ($LASTEXITCODE): $Exe $Arguments" }
}

Write-Host "== Dependências Python"
Invoke-Native $Python @("-m", "pip", "install", "--disable-pip-version-check", "-q", "-r", "requirements.txt", "pyinstaller")

Write-Host "== Ícone e versão"
$Version = (& $Python "instalador\gerar_recursos.py").Trim()
if ($LASTEXITCODE -ne 0) { throw "Falhou ao gerar ícone e versão" }
Write-Host "Versão $Version"

Write-Host "== PyInstaller"
Invoke-Native $Python @("-m", "PyInstaller", "--noconfirm", "--clean", "--log-level", "WARN",
                        "--distpath", "dist", "--workpath", "build\pyinstaller", "instalador\tradutor.spec")
$App = "dist\Tradutor de Legendas"
if (-not (Test-Path "$App\Tradutor de Legendas.exe")) { throw "O executável não foi gerado" }

Write-Host "== Versão portátil"
$Base = "Tradutor-de-Legendas-$Version"
$Zip = "dist\$Base-portatil.zip"
if (Test-Path $Zip) { Remove-Item $Zip }
Compress-Archive -Path $App -DestinationPath $Zip -CompressionLevel Optimal
Write-Host $Zip

if ($SemInstalador) { return }
Write-Host "== Instalador"
$Iscc = @("${env:ProgramFiles(x86)}", $env:ProgramFiles, "$env:LOCALAPPDATA\Programs") |
    ForEach-Object { Get-ChildItem "$_\Inno Setup *\ISCC.exe" -ErrorAction SilentlyContinue } |
    Sort-Object FullName -Descending | Select-Object -First 1 -ExpandProperty FullName
if (-not $Iscc) {
    if ($env:CI) { throw "Inno Setup não encontrado" }
    Write-Warning "Inno Setup 6 não encontrado: o instalador não foi gerado (só a versão portátil)."
    return
}
Invoke-Native $Iscc @("/Q", "/DAppVersion=$Version", "/DSourceDir=$Root\$App", "/DOutputDir=$Root\dist",
                      "/DIconFile=$Root\build\icone.ico", "instalador\setup.iss")
Write-Host "dist\$Base-instalador.exe"
