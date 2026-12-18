"""Aviso de versão nova do programa (releases do GitHub)."""

from __future__ import annotations

import json
import re
import ssl
import urllib.request

from . import __version__

APP_REPO = "manasomali/tradutor-legendas"
APP_URL = f"https://github.com/{APP_REPO}"
APP_API = f"https://api.github.com/repos/{APP_REPO}/releases/latest"
APP_RELEASES = f"{APP_URL}/releases/latest"


def _versao(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v))


def _ssl() -> ssl.SSLContext:
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def versao_nova() -> str | None:
    """Versão mais nova publicada no GitHub, se for mais nova que esta."""
    req = urllib.request.Request(APP_API, headers={"User-Agent": "tradutor-legendas",
                                                   "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=15, context=_ssl()) as r:
            tag = json.loads(r.read())["tag_name"]
    except Exception:  # noqa: BLE001  (sem internet, sem releases, limite da API...)
        return None
    return tag.lstrip("vV") if _versao(tag) > _versao(__version__) else None
