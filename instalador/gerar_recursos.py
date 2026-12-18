"""Gera build\\icone.ico e build\\versao.txt (detalhes do .exe no Windows) para o PyInstaller."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tradutor import __version__  # noqa: E402
from tradutor.gui import app_icon  # noqa: E402

BUILD = ROOT / "build"
BUILD.mkdir(exist_ok=True)
app_icon(256).save(BUILD / "icone.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (256, 256)])

nums = (tuple(int(x) for x in __version__.split(".")) + (0, 0, 0, 0))[:4]
(BUILD / "versao.txt").write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={nums}, prodvers={nums}),
  kids=[
    StringFileInfo([StringTable('041604B0', [
      StringStruct('CompanyName', 'manasomali'),
      StringStruct('FileDescription', 'Tradutor de Legendas'),
      StringStruct('FileVersion', '{__version__}'),
      StringStruct('InternalName', 'TradutorDeLegendas'),
      StringStruct('OriginalFilename', 'Tradutor de Legendas.exe'),
      StringStruct('ProductName', 'Tradutor de Legendas'),
      StringStruct('ProductVersion', '{__version__}')])]),
    VarFileInfo([VarStruct('Translation', [0x0416, 1200])])
  ]
)
""", encoding="utf-8")
print(__version__)
