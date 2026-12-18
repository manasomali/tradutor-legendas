# Receita do PyInstaller para gerar "dist\Tradutor de Legendas\Tradutor de Legendas.exe".
# Use instalador\build.ps1, que também gera o ícone e monta o instalador.
import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files

ROOT = Path(SPECPATH).parent
BUILD = ROOT / "build"
NOME = "Tradutor de Legendas"

a = Analysis(
    [str(ROOT / "tradutor.pyw")],
    pathex=[str(ROOT)],
    # customtkinter: temas; tkinterdnd2: a biblioteca tkdnd (arrastar e soltar)
    datas=collect_data_files("customtkinter") + collect_data_files("tkinterdnd2"),
    excludes=["pytest", "unittest", "pydoc_data", "test", "anthropic"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=NOME,
    console=bool(os.environ.get("TRADUTOR_CONSOLE")),  # para depurar
    icon=str(BUILD / "icone.ico"),
    version=str(BUILD / "versao.txt"),
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name=NOME, upx=False)
