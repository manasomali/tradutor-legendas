"""Motor de tradução: conversa com o Ollama (modelo local, gratuito) e traduz arquivos .srt.

Usado pela interface (gui.py) e pela linha de comando (tradutor_srt.py).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .paths import PROGRESSO_DIR
from .srt import Fala, gravar_srt, ler_arquivo, parse_srt

HOST_PADRAO = "http://127.0.0.1:11434"
MODELO_PADRAO = "translategemma:12b"
OLLAMA_SITE = "https://ollama.com/download"

# Modelos sugeridos na interface: nome, descrição, tamanho do download
MODELOS_SUGERIDOS = {
    "translategemma:12b": ("TranslateGemma 12B", "Recomendado · placa de vídeo com 10 GB ou mais", "8,1 GB"),
    "translategemma:4b": ("TranslateGemma 4B", "Leve · para PCs mais simples, um pouco menos preciso", "3,3 GB"),
}

# Prompt oficial do TranslateGemma (uma única mensagem de usuário; 2 linhas em branco antes do texto)
PROMPT_TRANSLATEGEMMA = (
    "You are a professional English (en) to Portuguese (pt-BR) translator. Your goal is to "
    "accurately convey the meaning and nuances of the original English text while adhering to "
    "Portuguese grammar, vocabulary, and cultural sensitivities.\n"
    "Produce only the Portuguese translation, without any additional explanations or commentary. "
    "Please translate the following English text into Portuguese:\n\n\n{texto}"
)

# Para modelos de uso geral (gemma3, qwen3, llama...)
PROMPT_GERAL = """Você é um tradutor profissional de legendas de filmes e séries, do inglês para o \
português do Brasil.
Regras:
- Português brasileiro natural, como numa legenda de streaming; adapte gírias e expressões.
- Use "você" como padrão; "senhor/senhora" quando o contexto pedir formalidade.
- Seja conciso (legendas são lidas rápido).
- Mantenha nomes próprios.
- Cada linha começa com [número]. Devolva EXATAMENTE as mesmas linhas, na mesma ordem, cada \
uma começando com o mesmo [número], só com o texto traduzido. Não junte nem divida linhas.
- Preserve tags como <i>, </i>, <b>, notas musicais ♪ e hífens de diálogo.
- Responda só com as linhas traduzidas, sem comentários.

Traduza:

{texto}"""

TAG_ASS_RE = re.compile(r"^((?:\{\\[^}]*\})+)")
ITALICO_RE = re.compile(r"^\s*<i>(.*)</i>\s*$", re.I | re.S)
LINHA_RE = re.compile(r"^\s*\[(\d+)\]\s?(.*)$")
SEM_JANELA = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW


class Cancelado(Exception):
    pass


class ErroOllama(Exception):
    """Problema com o Ollama que a pessoa precisa resolver (mensagem pronta para mostrar)."""


# --------------------------------------------------------------------------
# Ollama: servidor, modelos e download
# --------------------------------------------------------------------------

def _abrir(url: str, dados: dict | None = None, timeout: float = 600):
    req = urllib.request.Request(
        url,
        data=json.dumps(dados).encode("utf-8") if dados is not None else None,
        headers={"Content-Type": "application/json"},
    )
    return urllib.request.urlopen(req, timeout=timeout)


def encontrar_ollama() -> Path | None:
    """Caminho do ollama.exe, se estiver instalado."""
    achado = shutil.which("ollama")
    if achado:
        return Path(achado)
    padrao = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
    return padrao if padrao.exists() else None


def servidor_ativo(host: str = HOST_PADRAO) -> bool:
    try:
        with _abrir(host.rstrip("/") + "/api/version", timeout=2) as r:
            return r.status == 200
    except (urllib.error.URLError, OSError, ValueError):
        return False


def iniciar_ollama(host: str = HOST_PADRAO, espera: float = 20) -> bool:
    """Liga o Ollama (o aplicativo da bandeja, ou só o servidor) e espera ele responder."""
    if servidor_ativo(host):
        return True
    exe = encontrar_ollama()
    if exe is None:
        return False
    app = exe.with_name("ollama app.exe")
    try:
        if app.exists():
            subprocess.Popen([str(app)], creationflags=SEM_JANELA, close_fds=True)
        else:
            subprocess.Popen([str(exe), "serve"], creationflags=SEM_JANELA, close_fds=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return False
    limite = time.monotonic() + espera
    while time.monotonic() < limite:
        if servidor_ativo(host):
            return True
        time.sleep(0.5)
    return False


def modelos_instalados(host: str = HOST_PADRAO) -> list[str]:
    with _abrir(host.rstrip("/") + "/api/tags", timeout=5) as r:
        return sorted(m["name"] for m in json.loads(r.read())["models"])


def tem_modelo(modelo: str, instalados: list[str]) -> bool:
    nomes = set(instalados) | {m.removesuffix(":latest") for m in instalados}
    return modelo in nomes or modelo.removesuffix(":latest") in nomes


def baixar_modelo(modelo: str, progresso: Callable[[float | None, str], None],
                  cancelar: threading.Event, host: str = HOST_PADRAO) -> None:
    """Baixa um modelo pelo Ollama (/api/pull), informando o progresso."""
    camadas: dict[str, tuple[int, int]] = {}
    with _abrir(host.rstrip("/") + "/api/pull", {"model": modelo, "stream": True},
                timeout=60) as r:
        for linha in r:
            if cancelar.is_set():
                raise Cancelado()
            if not linha.strip():
                continue
            ev = json.loads(linha)
            if ev.get("error"):
                raise ErroOllama(f"Erro ao baixar o modelo: {ev['error']}")
            if ev.get("digest") and ev.get("total"):
                camadas[ev["digest"]] = (ev.get("completed", 0), ev["total"])
                feito = sum(c for c, _ in camadas.values())
                total = sum(t for _, t in camadas.values())
                progresso(feito / total if total else None,
                          f"{feito / 1e9:.1f} de {total / 1e9:.1f} GB")
            else:
                status = ev.get("status", "")
                progresso(None, {"pulling manifest": "Preparando o download...",
                                 "verifying sha256 digest": "Conferindo o arquivo...",
                                 "writing manifest": "Finalizando...",
                                 "success": "Pronto!"}.get(status, status))


OLLAMA_INSTALADOR = "https://ollama.com/download/OllamaSetup.exe"


def _assinatura_ollama(arquivo: Path) -> bool:
    """Confere se o instalador tem assinatura digital válida da Ollama Inc."""
    cmd = ("$s = Get-AuthenticodeSignature -LiteralPath $env:ARQ; "
           "if ($s.Status -eq 'Valid') { $s.SignerCertificate.Subject }")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd],
                           capture_output=True, text=True, timeout=60, creationflags=SEM_JANELA,
                           env={**os.environ, "ARQ": str(arquivo)})
    except (OSError, subprocess.TimeoutExpired):
        return False
    return bool(re.search(r"(^|, )O=Ollama Inc\.(,|$)", r.stdout.strip()))


def instalar_ollama(progresso: Callable[[float | None, str], None],
                    cancelar: threading.Event) -> None:
    """Baixa o instalador oficial do Ollama, confere a assinatura e instala (só para o usuário,
    sem pedir administrador). É o mesmo que o script oficial https://ollama.com/install.ps1 faz."""
    import tempfile
    destino = Path(tempfile.gettempdir()) / "OllamaSetup.exe"
    progresso(None, "Conectando...")
    req = urllib.request.Request(OLLAMA_INSTALADOR, headers={"User-Agent": "tradutor-legendas"})
    with urllib.request.urlopen(req, timeout=60) as r, open(destino, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        feito = 0
        while True:
            if cancelar.is_set():
                raise Cancelado()
            bloco = r.read(1 << 20)
            if not bloco:
                break
            f.write(bloco)
            feito += len(bloco)
            progresso(feito / total if total else None,
                      f"{feito / 1e9:.1f} de {total / 1e9:.1f} GB" if total else f"{feito / 1e9:.1f} GB")
    progresso(None, "Conferindo a assinatura...")
    if not _assinatura_ollama(destino):
        destino.unlink(missing_ok=True)
        raise ErroOllama("O instalador baixado não tem a assinatura digital da Ollama. "
                         "Instale pelo site: " + OLLAMA_SITE)
    progresso(None, "Instalando...")
    proc = subprocess.run([str(destino), "/VERYSILENT", "/NORESTART", "/SUPPRESSMSGBOXES"],
                          creationflags=SEM_JANELA)
    destino.unlink(missing_ok=True)
    if proc.returncode != 0:
        raise ErroOllama(f"A instalação do Ollama falhou (código {proc.returncode}).")
    progresso(None, "Ligando o Ollama...")
    iniciar_ollama(espera=40)


class Ollama:
    def __init__(self, modelo: str = MODELO_PADRAO, host: str = HOST_PADRAO):
        self.host = host.rstrip("/")
        self.modelo = modelo
        self.especialista = "translategemma" in modelo.lower()

    def verificar(self) -> None:
        """Garante que o Ollama está rodando e o modelo baixado (liga o Ollama se preciso)."""
        if not servidor_ativo(self.host) and not iniciar_ollama(self.host):
            if encontrar_ollama() is None:
                raise ErroOllama("O Ollama não está instalado. Baixe em " + OLLAMA_SITE)
            raise ErroOllama("Não foi possível ligar o Ollama. Abra o aplicativo Ollama pelo "
                             "menu Iniciar e tente de novo.")
        if not tem_modelo(self.modelo, modelos_instalados(self.host)):
            raise ErroOllama(f"O modelo {self.modelo} ainda não foi baixado "
                             "(Configurações → Modelo de tradução).")

    def traduzir(self, texto: str) -> str:
        modelo_prompt = PROMPT_TRANSLATEGEMMA if self.especialista else PROMPT_GERAL
        dados = {
            "model": self.modelo,
            "messages": [{"role": "user", "content": modelo_prompt.format(texto=texto)}],
            "stream": False,
            "keep_alive": "15m",
            "options": {"temperature": 0, "num_ctx": 4096},
        }
        if not self.especialista:
            dados["think"] = False
        with _abrir(self.host + "/api/chat", dados) as r:
            resp = json.loads(r.read().decode("utf-8"))
        return resp["message"]["content"].strip()


# --------------------------------------------------------------------------
# Preparação das falas
# --------------------------------------------------------------------------

def separar_tags(texto: str) -> tuple[str, str, str]:
    """'{\\an8}<i>Oi</i>' -> ('{\\an8}<i>', 'Oi', '</i>').

    Códigos ASS e o itálico que envolve a fala inteira não vão para o modelo
    (ele às vezes estraga as tags); são recolocados depois.
    """
    prefixo, sufixo = "", ""
    m = TAG_ASS_RE.match(texto)
    if m:
        prefixo, texto = m.group(1), texto[m.end():]
    m = ITALICO_RE.match(texto)
    if m and "<i>" not in m.group(1).lower():
        prefixo, texto, sufixo = prefixo + "<i>", m.group(1), "</i>"
    return prefixo, texto, sufixo


def consertar_tags(texto: str) -> str:
    """'<i">' -> '<i>' etc. (tags simples que o modelo deformou)."""
    return re.sub(r"<\s*(/?)\s*([ibu])\b[^>]*>", r"<\1\2>", texto, flags=re.I)


def para_modelo(texto: str) -> str:
    # A fala vai numa linha só; as quebras são refeitas depois (do_modelo).
    return " ".join(l.strip() for l in texto.split("\n") if l.strip())


def quebrar_em_duas(texto: str) -> str:
    """Divide em 2 linhas equilibradas, no espaço mais perto do meio."""
    meio = len(texto) // 2
    espacos = [i for i, c in enumerate(texto) if c == " "]
    if not espacos:
        return texto
    corte = min(espacos, key=lambda i: abs(i - meio))
    return texto[:corte].rstrip() + "\n" + texto[corte + 1:].lstrip()


def do_modelo(texto: str, original: str) -> str:
    """Refaz as quebras de linha da fala traduzida a partir do formato do original."""
    texto = re.sub(r"\s*<br\s*/?>\s*", " ", texto, flags=re.I)
    texto = consertar_tags(re.sub(r"\s+", " ", texto).strip())
    linhas_orig = [l.strip() for l in original.split("\n") if l.strip()]

    # Diálogo: "- Oi.\n- Tudo bem?" -> uma linha por pessoa
    if len(linhas_orig) >= 2 and all(l.startswith("-") for l in linhas_orig):
        pedacos = [p.strip() for p in re.split(r"(?:^|\s)-\s*", texto) if p.strip()]
        if len(pedacos) == len(linhas_orig):
            return "\n".join("- " + p for p in pedacos)

    if len(texto) > 42 or (len(linhas_orig) >= 2 and len(texto) > 30):
        return quebrar_em_duas(texto)
    return texto


def limpar_resposta_unica(texto: str) -> str:
    # Às vezes o modelo devolve o marcador mesmo traduzindo uma fala sozinha
    m = LINHA_RE.match(texto)
    if m and "\n" not in texto.strip():
        texto = m.group(2)
    return texto.strip()


# --------------------------------------------------------------------------
# Tradução de lotes com conferência
# --------------------------------------------------------------------------

class Tradutor:
    def __init__(self, ollama: Ollama, falas: list[Fala]):
        self.ollama = ollama
        self.por_id = {f.id: f for f in falas}
        self.chamadas = 0
        self.refeitas = 0

    def _uma(self, fid: int) -> str:
        fala = self.por_id[fid]
        pre, corpo, suf = separar_tags(fala.texto)
        if not re.search(r"[A-Za-z]", corpo):  # só música/números/símbolos
            return fala.texto
        self.chamadas += 1
        saida = limpar_resposta_unica(self.ollama.traduzir(para_modelo(corpo)))
        return pre + do_modelo(saida, corpo) + suf if saida else fala.texto

    def lote(self, ids: list[int]) -> dict[int, str]:
        if len(ids) == 1:
            return {ids[0]: self._uma(ids[0])}

        partes = {}
        linhas = []
        for n, fid in enumerate(ids, start=1):
            pre, corpo, suf = separar_tags(self.por_id[fid].texto)
            partes[n] = (fid, pre, corpo, suf)
            linhas.append(f"[{n}] {para_modelo(corpo)}")

        self.chamadas += 1
        resposta = self.ollama.traduzir("\n".join(linhas))

        # Conferência rígida: exatamente [1], [2], ..., [n], em ordem, uma linha cada.
        achados: dict[int, str] = {}
        ok = True
        for linha in (l for l in resposta.split("\n") if l.strip()):
            m = LINHA_RE.match(linha)
            if not m or int(m.group(1)) != len(achados) + 1 or not m.group(2).strip():
                ok = False
                break
            achados[int(m.group(1))] = m.group(2).strip()

        if ok and len(achados) == len(partes):
            return {
                fid: pre + do_modelo(achados[n], corpo) + suf
                for n, (fid, pre, corpo, suf) in partes.items()
            }

        # Numeração bagunçada: divide em dois e tenta de novo
        self.refeitas += 1
        meio = len(ids) // 2
        return {**self.lote(ids[:meio]), **self.lote(ids[meio:])}


# --------------------------------------------------------------------------
# Tradução de um arquivo inteiro
# --------------------------------------------------------------------------

@dataclass
class Progresso:
    feitas: int          # falas traduzidas
    total: int
    restante_s: float | None  # estimativa do tempo que falta
    exemplo: str = ""    # uma fala recém-traduzida, para mostrar na tela


@dataclass
class Resultado:
    saida: Path
    falas: int
    segundos: float
    chamadas: int
    refeitas: int


def _arquivo_progresso(entrada: Path, modelo: str) -> Path:
    """Progresso salvo fora da pasta da legenda, numa pasta de dados do programa."""
    try:
        conteudo = entrada.read_bytes()
    except OSError:
        conteudo = str(entrada).encode()
    chave = hashlib.sha1(conteudo + modelo.encode()).hexdigest()[:16]
    return PROGRESSO_DIR / f"{chave}.json"


def traduzir_arquivo(entrada: Path, saida: Path, *, modelo: str = MODELO_PADRAO,
                     host: str = HOST_PADRAO, lote: int = 20, bom: bool = False,
                     recomecar: bool = False,
                     progresso: Callable[[Progresso], None] | None = None,
                     cancelar: threading.Event | None = None) -> Resultado:
    """Traduz `entrada` e grava `saida`. Salva o progresso a cada lote: se for interrompida,
    a próxima chamada continua de onde parou."""
    falas = parse_srt(ler_arquivo(entrada))
    if not falas:
        raise ValueError("nenhuma fala encontrada; o arquivo é um .srt válido?")

    ollama = Ollama(modelo, host)
    ollama.verificar()

    arq_prog = _arquivo_progresso(entrada, modelo)
    traducoes: dict[int, str] = {}
    if arq_prog.exists() and not recomecar:
        try:
            salvo = json.loads(arq_prog.read_text(encoding="utf-8"))
            if salvo.get("total") == len(falas):
                traducoes = {int(k): v for k, v in salvo["traducoes"].items()}
        except (OSError, json.JSONDecodeError, KeyError):
            pass

    lote = max(1, lote)
    lotes = [[f.id for f in falas[i:i + lote]] for i in range(0, len(falas), lote)]
    pendentes = [l for l in lotes if not all(i in traducoes for i in l)]
    tradutor = Tradutor(ollama, falas)
    inicio = time.monotonic()
    ja_feitas = len(traducoes)
    if progresso:
        progresso(Progresso(len(traducoes), len(falas), None))

    for k, ids in enumerate(pendentes, start=1):
        if cancelar is not None and cancelar.is_set():
            raise Cancelado()
        traducoes.update(tradutor.lote(ids))
        PROGRESSO_DIR.mkdir(parents=True, exist_ok=True)
        arq_prog.write_text(json.dumps({"total": len(falas), "traducoes": traducoes},
                                       ensure_ascii=False), encoding="utf-8")
        if progresso:
            decorrido = time.monotonic() - inicio
            feitas_agora = len(traducoes) - ja_feitas
            faltam = len(falas) - len(traducoes)
            restante = decorrido / feitas_agora * faltam if feitas_agora else None
            # mostra uma fala com texto de verdade (não só "♪" ou "[risos]")
            exemplo = next((traducoes[i] for i in reversed(ids)
                            if len(re.sub(r"<[^>]+>|\{[^}]*\}", "", traducoes[i])) > 12),
                           traducoes[ids[-1]])
            progresso(Progresso(len(traducoes), len(falas), restante, exemplo))

    saida.parent.mkdir(parents=True, exist_ok=True)
    gravar_srt(saida, falas, traducoes, bom)
    arq_prog.unlink(missing_ok=True)
    return Resultado(saida, len(falas), time.monotonic() - inicio, tradutor.chamadas,
                     tradutor.refeitas)
