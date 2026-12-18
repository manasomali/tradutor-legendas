"""Leitura e escrita de arquivos .srt."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


# --------------------------------------------------------------------------
# SRT: leitura e escrita
# --------------------------------------------------------------------------

@dataclass
class Fala:
    id: int          # índice sequencial interno (1..N), não o número do arquivo
    numero: str      # número original do bloco
    tempo: str       # "00:00:01,000 --> 00:00:03,000"
    texto: str       # pode ter várias linhas


TEMPO_RE = re.compile(
    r"^\s*\d{1,2}:\d{2}:\d{2}[,.]\d{1,3}\s*-->\s*\d{1,2}:\d{2}:\d{2}[,.]\d{1,3}.*$"
)


def ler_arquivo(caminho: Path) -> str:
    dados = caminho.read_bytes()
    for codificacao in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
        try:
            texto = dados.decode(codificacao)
            if codificacao == "utf-16" and not dados.startswith((b"\xff\xfe", b"\xfe\xff")):
                continue
            return texto
        except UnicodeDecodeError:
            continue
    return dados.decode("utf-8", errors="replace")


def parse_srt(conteudo: str) -> list[Fala]:
    conteudo = conteudo.replace("\r\n", "\n").replace("\r", "\n")
    linhas = conteudo.split("\n")
    falas: list[Fala] = []
    i = 0
    n = len(linhas)
    while i < n:
        # pula linhas vazias
        while i < n and not linhas[i].strip():
            i += 1
        if i >= n:
            break
        numero = ""
        # bloco padrão: número, tempo, texto
        if i + 1 < n and linhas[i].strip().isdigit() and TEMPO_RE.match(linhas[i + 1]):
            numero = linhas[i].strip()
            tempo = linhas[i + 1].strip()
            i += 2
        elif TEMPO_RE.match(linhas[i]):  # bloco sem número
            tempo = linhas[i].strip()
            i += 1
        else:
            i += 1  # lixo: ignora
            continue
        texto_linhas = []
        while i < n and linhas[i].strip():
            # um novo bloco colado sem linha em branco
            if (linhas[i].strip().isdigit() and i + 1 < n and TEMPO_RE.match(linhas[i + 1])):
                break
            texto_linhas.append(linhas[i].rstrip())
            i += 1
        falas.append(Fala(len(falas) + 1, numero or str(len(falas) + 1), tempo, "\n".join(texto_linhas)))
    return falas


def montar_srt(falas: list[Fala], traducoes: dict[int, str]) -> str:
    blocos = []
    for k, f in enumerate(falas, start=1):
        texto = traducoes.get(f.id, f.texto)
        blocos.append(f"{k}\n{f.tempo}\n{texto}")
    return "\n\n".join(blocos) + "\n"


def saida_padrao(entrada: Path) -> Path:
    """filme.en.srt -> filme.pt-BR.srt"""
    base = re.sub(r"(\.en|\.eng|\.english)$", "", entrada.stem, flags=re.I)
    return entrada.with_name(base + ".pt-BR.srt")


def gravar_srt(caminho: Path, falas: list[Fala], traducoes: dict[int, str], bom: bool) -> None:
    # CRLF: padrão do formato SRT, compatível com qualquer player
    caminho.write_text(montar_srt(falas, traducoes), encoding="utf-8-sig" if bom else "utf-8",
                       newline="\r\n")


def duracao(falas: list[Fala]) -> str:
    """Até onde vai a última fala, ex.: '1h42min' ou '23min'."""
    if not falas:
        return ""
    m = re.search(r"-->\s*(\d{1,2}):(\d{2}):(\d{2})", falas[-1].tempo)
    if not m:
        return ""
    h, mi = int(m.group(1)), int(m.group(2))
    if not h and not mi:
        return ""
    return f"{h}h{mi:02d}min" if h else f"{mi}min"
