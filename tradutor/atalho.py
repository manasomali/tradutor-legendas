"""Atalho do programa na área de trabalho (usado pelo instalar.bat, na instalação pelo código-fonte;
o instalador cria os atalhos ele mesmo)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from .paths import APP_DIR, FROZEN

NOME_ATALHO = "Tradutor de Legendas.lnk"
SEM_JANELA = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW


def _pythonw() -> Path:
    """pythonw.exe abre o programa sem janela de console."""
    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe")
    return pythonw if pythonw.exists() else exe


def alvo() -> tuple[Path, str]:
    """Programa a abrir e seus argumentos: o executável, ou o pythonw.exe com o script."""
    if FROZEN:
        return Path(sys.executable), ""
    return _pythonw(), '"' + str(APP_DIR / "tradutor.pyw") + '"'


def _ps(valor) -> str:
    return "'" + str(valor).replace("'", "''") + "'"


def criar_atalho(icone: Path | None = None) -> Path:
    """Cria (ou atualiza) o atalho na área de trabalho do usuário. Usa a pasta real da
    área de trabalho, que pode estar no OneDrive."""
    if sys.platform != "win32":
        raise OSError("Disponível apenas no Windows")
    exe, argumentos = alvo()
    linhas = [
        "[Console]::OutputEncoding = [Text.Encoding]::UTF8",
        "$desk = [Environment]::GetFolderPath('Desktop')",
        f"$path = Join-Path $desk {_ps(NOME_ATALHO)}",
        "$lnk = (New-Object -ComObject WScript.Shell).CreateShortcut($path)",
        f"$lnk.TargetPath = {_ps(exe)}",
        f"$lnk.Arguments = {_ps(argumentos)}",
        f"$lnk.WorkingDirectory = {_ps(APP_DIR)}",
        "$lnk.Description = 'Traduz legendas .srt do inglês para o português do Brasil'",
    ]
    if icone and Path(icone).exists():
        linhas.append(f"$lnk.IconLocation = {_ps(f'{icone},0')}")
    linhas += ["$lnk.Save()", "Write-Output $path"]
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", "; ".join(linhas)],
                       capture_output=True, encoding="utf-8", errors="replace",
                       creationflags=SEM_JANELA)
    if r.returncode != 0:
        raise OSError((r.stderr or r.stdout).strip() or "falha ao criar o atalho")
    return Path(r.stdout.strip().splitlines()[-1])
