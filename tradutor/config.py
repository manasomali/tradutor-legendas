"""Configurações salvas entre uma execução e outra (dados/config.json)."""

from __future__ import annotations

import json

from .motor import MODELO_PADRAO
from .paths import CONFIG_FILE

PADRAO = {
    "modelo": MODELO_PADRAO,
    "lote": 20,
    "bom": False,
    "saida_modo": "mesma",   # "mesma": ao lado da legenda original; "pasta": saida_pasta
    "saida_pasta": "",
    "aparencia": "dark",
    "ultima_pasta": "",
}


def carregar() -> dict:
    cfg = dict(PADRAO)
    try:
        cfg.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return cfg


def salvar(cfg: dict) -> None:
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
