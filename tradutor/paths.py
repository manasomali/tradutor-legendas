"""Onde ficam o programa e os dados.

Rodando pelo código-fonte, os dados ficam na pasta do projeto (`dados\\`).
Rodando pelo executável (PyInstaller), o programa fica na pasta de instalação e os dados em
%LOCALAPPDATA%\\Tradutor de Legendas, que sobrevive a atualizações e desinstalação.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from . import APP_NAME

FROZEN = bool(getattr(sys, "frozen", False))

if FROZEN:
    APP_DIR = Path(sys.executable).resolve().parent
    DATA_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / APP_NAME
else:
    APP_DIR = Path(__file__).resolve().parent.parent
    DATA_DIR = APP_DIR / "dados"

CONFIG_FILE = DATA_DIR / "config.json"
LOG_FILE = DATA_DIR / "tradutor.log"
PROGRESSO_DIR = DATA_DIR / "progresso"
