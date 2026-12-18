#!/usr/bin/env python3
"""
Tradutor de legendas .srt  (inglês -> português do Brasil)

Usa o Claude Opus 5.5 (Anthropic) com o filme INTEIRO como contexto:
  1. Lê o .srt e envia a legenda completa ao modelo (com prompt caching,
     então o texto é cobrado cheio só uma vez).
  2. Gera um "guia de tradução": personagens, gênero, tratamento
     (você/senhor), termos e nomes recorrentes — para manter tudo consistente.
  3. Traduz em lotes de falas, com saída JSON estruturada (cada fala volta
     com o mesmo id), preservando tempos, tags <i>, {\\an8}, ♪ etc.
  4. Salva progresso a cada lote: se cair no meio, é só rodar de novo.

Uso:
    python tradutor_srt_claude.py filme.srt
    python tradutor_srt_claude.py filme.srt -o filme.pt-BR.srt --lote 60 --workers 4
    python tradutor_srt_claude.py filme.srt --simular      # só mostra estatísticas
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

MODELO = "claude-opus-5-5"
# Preços do Claude Opus 5.5 (US$ por milhão de tokens) – só para a estimativa final.
PRECO_ENTRADA = 4.00
PRECO_SAIDA = 20.00
PRECO_CACHE_LEITURA = 0.20
PRECO_CACHE_ESCRITA = 5.00  # 1.25x entrada (TTL 5 min)


from tradutor.srt import Fala, ler_arquivo, parse_srt, montar_srt  # noqa: E402


# --------------------------------------------------------------------------
# Prompts
# --------------------------------------------------------------------------

INSTRUCOES = """Você é um tradutor profissional de legendas de cinema e TV, especialista em \
traduzir do inglês para o português do Brasil (pt-BR).

Diretrizes de tradução:
- Português brasileiro natural e fluente, como numa boa legenda de streaming. Nada de \
tradução literal: adapte gírias, expressões idiomáticas, piadas e trocadilhos para algo que \
funcione em português, mantendo tom, registro e personalidade de cada personagem.
- Use "você" como padrão. Use "senhor/senhora" quando o contexto pedir formalidade \
(hierarquia, desconhecidos, respeito). Mantenha o mesmo tratamento entre os mesmos \
personagens ao longo do filme.
- Concordância de gênero correta: descubra pelo contexto quem fala e com quem.
- Nomes próprios de pessoas, lugares e marcas permanecem como estão (salvo nomes com \
tradução consagrada no Brasil).
- Legendas precisam ser lidas rápido: seja conciso. Mire em no máximo ~42 caracteres por \
linha e no máximo 2 linhas por fala. Se o original tiver 2 linhas, distribua o texto \
traduzido em até 2 linhas equilibradas.
- Preserve EXATAMENTE a formatação: tags HTML (<i>, </i>, <b>, <font ...>), códigos ASS \
como {\\an8}, notas musicais ♪/♫, travessões/hífens de diálogo no início das linhas \
("- Oi." / "- Tudo bem?") e quebras de linha correspondentes.
- Legendas para surdos (SDH): traduza descrições entre colchetes ou parênteses \
([laughs] -> [risos], (door slams) -> (porta bate)) e nomes de quem fala em maiúsculas \
("JOHN:" fica "JOHN:").
- Letras de música: traduza mantendo o sentido; se for uma música famosa cujo nome é o \
título, mantenha o título.
- Cada fala é traduzida separadamente: NUNCA junte, divida, omita ou reordene falas. \
Uma frase pode continuar na fala seguinte (ex.: termina com "..." ou sem pontuação); \
traduza de forma que a continuação funcione entre as duas falas.
- Se a fala já estiver em português, ou for só um som/nome/número, devolva-a adequada \
(sem inventar conteúdo).
- Abaixo está a legenda COMPLETA em inglês, para você ter o contexto do filme inteiro. \
Cada fala é identificada por [id]."""

PEDIDO_GUIA = """Antes de traduzir, prepare um guia de tradução curto (em português) para \
garantir consistência ao longo de todo o filme. Inclua:
1. Personagens principais: nome, gênero, e como se relacionam.
2. Tratamento: quem chama quem de "você" e quem usa "senhor/senhora" ou formas mais formais.
3. Nomes, apelidos, lugares, organizações, termos técnicos e bordões recorrentes, com a \
tradução escolhida (ou "manter em inglês").
4. Tom geral (gênero do filme, época, registro de linguagem, gírias de cada personagem).
Seja objetivo: no máximo ~60 linhas. Responda só com o guia."""

ESQUEMA_SAIDA = {
    "type": "object",
    "properties": {
        "traducoes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "texto": {"type": "string"},
                },
                "required": ["id", "texto"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["traducoes"],
    "additionalProperties": False,
}


def legenda_como_texto(falas: list[Fala]) -> str:
    return "\n".join(f"[{f.id}] {f.texto}" for f in falas)


# --------------------------------------------------------------------------
# Chamadas à API
# --------------------------------------------------------------------------

class Tradutor:
    def __init__(self, falas: list[Fala], esforco: str, usar_guia: bool):
        import anthropic  # importado aqui para --simular funcionar sem o pacote

        self.anthropic = anthropic
        self.client = anthropic.Anthropic(max_retries=5)
        self.falas = falas
        self.por_id = {f.id: f for f in falas}
        self.esforco = esforco
        self.usar_guia = usar_guia
        self.guia = ""
        self.uso = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0}
        self._lock = threading.Lock()

        # Bloco fixo e grande -> cache. Mesmo prefixo em todas as chamadas.
        self.sistema_base = [
            {"type": "text", "text": INSTRUCOES},
            {
                "type": "text",
                "text": "<legenda_original>\n" + legenda_como_texto(falas) + "\n</legenda_original>",
                "cache_control": {"type": "ephemeral"},
            },
        ]

    # -- infraestrutura ----------------------------------------------------

    def _registrar_uso(self, resposta) -> None:
        u = resposta.usage
        with self._lock:
            self.uso["input"] += u.input_tokens or 0
            self.uso["output"] += u.output_tokens or 0
            self.uso["cache_read"] += getattr(u, "cache_read_input_tokens", 0) or 0
            self.uso["cache_write"] += getattr(u, "cache_creation_input_tokens", 0) or 0

    def _chamar(self, sistema: list, pedido: str, formato: dict | None) -> str:
        """Faz uma chamada em streaming e devolve o texto final."""
        params = dict(
            model=MODELO,
            max_tokens=64000,
            system=sistema,
            messages=[{"role": "user", "content": pedido}],
            output_config={"effort": self.esforco},  # thinking adaptativo (padrão do modelo)
            # Se o modelo recusar por engano (classificador de segurança, ex. filme
            # de ação/crime), a API refaz a chamada num modelo reserva automaticamente.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        if formato:
            params["output_config"] = {"effort": self.esforco, "format": formato}

        with self.client.beta.messages.stream(**params) as stream:
            resposta = stream.get_final_message()
        self._registrar_uso(resposta)

        if resposta.stop_reason == "refusal":
            raise RuntimeError("o modelo recusou este trecho (refusal)")
        if resposta.stop_reason == "max_tokens":
            raise RuntimeError("resposta cortada (max_tokens) – use um lote menor")

        # Se houve troca de modelo no meio (fallback), vale só o que veio depois.
        partes: list[str] = []
        for bloco in resposta.content:
            if bloco.type == "fallback":
                partes = []
            elif bloco.type == "text":
                partes.append(bloco.text)
        return "".join(partes)

    # -- etapas --------------------------------------------------------------

    def gerar_guia(self) -> str:
        self.guia = self._chamar(self.sistema_base, PEDIDO_GUIA, None).strip()
        return self.guia

    def _sistema_traducao(self) -> list:
        if not self.guia:
            return self.sistema_base
        return self.sistema_base + [
            {
                "type": "text",
                "text": "<guia_de_traducao>\n" + self.guia + "\n</guia_de_traducao>",
                "cache_control": {"type": "ephemeral"},
            }
        ]

    def traduzir_lote(self, ids: list[int], tentativas: int = 3) -> dict[int, str]:
        trecho = "\n\n".join(f"[{i}]\n{self.por_id[i].texto}" for i in ids)
        pedido = (
            f"Traduza para português do Brasil as falas de [{ids[0]}] a [{ids[-1]}] "
            f"({len(ids)} falas). Use o filme inteiro como contexto (inclusive falas "
            "anteriores e seguintes) e siga o guia de tradução.\n"
            "Devolva JSON com um item por fala, com o MESMO id e o texto traduzido "
            "(use \\n para quebra de linha, preservando as tags).\n\n"
            f"<falas_para_traduzir>\n{trecho}\n</falas_para_traduzir>"
        )
        formato = {"type": "json_schema", "schema": ESQUEMA_SAIDA}
        esperado = set(ids)
        ultimo_erro: Exception | None = None

        for tentativa in range(1, tentativas + 1):
            try:
                texto = self._chamar(self._sistema_traducao(), pedido, formato)
                dados = json.loads(texto)
                resultado = {}
                for item in dados["traducoes"]:
                    if item["id"] in esperado:
                        resultado[item["id"]] = item["texto"].replace("\r\n", "\n").strip("\n")
                faltando = esperado - resultado.keys()
                if faltando:
                    raise ValueError(f"faltaram {len(faltando)} falas: {sorted(faltando)[:10]}")
                # Fala original não vazia não deve virar vazia
                for i in ids:
                    if self.por_id[i].texto.strip() and not resultado[i].strip():
                        resultado[i] = self.por_id[i].texto
                return resultado
            except (json.JSONDecodeError, KeyError, ValueError, RuntimeError) as e:
                ultimo_erro = e
                print(f"   ! lote {ids[0]}-{ids[-1]}: {e} (tentativa {tentativa}/{tentativas})",
                      file=sys.stderr)
                time.sleep(2 * tentativa)
        raise RuntimeError(f"lote {ids[0]}-{ids[-1]} falhou: {ultimo_erro}")

    def custo_estimado(self) -> float:
        u = self.uso
        return (
            u["input"] * PRECO_ENTRADA
            + u["output"] * PRECO_SAIDA
            + u["cache_read"] * PRECO_CACHE_LEITURA
            + u["cache_write"] * PRECO_CACHE_ESCRITA
        ) / 1_000_000


# --------------------------------------------------------------------------
# Programa principal
# --------------------------------------------------------------------------

def dividir(ids: list[int], tamanho: int) -> list[list[int]]:
    return [ids[i:i + tamanho] for i in range(0, len(ids), tamanho)]


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")

    ap = argparse.ArgumentParser(description="Traduz legendas .srt do inglês para pt-BR com o Claude.")
    ap.add_argument("entrada", type=Path, help="arquivo .srt em inglês")
    ap.add_argument("-o", "--saida", type=Path, help="arquivo de saída (padrão: <nome>.pt-BR.srt)")
    ap.add_argument("--lote", type=int, default=60, help="falas por chamada (padrão 60)")
    ap.add_argument("--workers", type=int, default=4, help="chamadas em paralelo (padrão 4)")
    ap.add_argument("--esforco", default="medium", choices=["low", "medium", "high", "xhigh", "max"],
                    help="nível de raciocínio do modelo (padrão medium; high = mais caprichado e caro)")
    ap.add_argument("--sem-guia", action="store_true", help="pula a etapa do guia de tradução")
    ap.add_argument("--bom", action="store_true",
                    help="grava UTF-8 com BOM (algumas TVs/players antigos precisam)")
    ap.add_argument("--recomecar", action="store_true", help="ignora progresso salvo")
    ap.add_argument("--simular", action="store_true", help="só lê o arquivo e mostra estatísticas")
    args = ap.parse_args()

    if not args.entrada.exists():
        print(f"Arquivo não encontrado: {args.entrada}", file=sys.stderr)
        return 1

    falas = parse_srt(ler_arquivo(args.entrada))
    if not falas:
        print("Nenhuma fala encontrada – o arquivo é um .srt válido?", file=sys.stderr)
        return 1

    saida = args.saida or args.entrada.with_name(
        re.sub(r"(\.en|\.eng|\.english)?$", "", args.entrada.stem, flags=re.I) + ".pt-BR.srt"
    )
    progresso_path = saida.with_name(saida.name + ".progresso.json")

    lotes = dividir([f.id for f in falas], max(1, args.lote))
    caracteres = sum(len(f.texto) for f in falas)
    print(f"Legenda: {args.entrada.name} – {len(falas)} falas, ~{caracteres // 4:,} tokens de texto")
    print(f"Modelo: {MODELO} | esforço: {args.esforco} | {len(lotes)} lotes de até {args.lote} falas")

    if args.simular:
        for f in falas[:5]:
            print(f"  [{f.id}] {f.tempo} | {f.texto!r}")
        return 0

    # progresso salvo
    traducoes: dict[int, str] = {}
    guia_salvo = ""
    if progresso_path.exists() and not args.recomecar:
        try:
            salvo = json.loads(progresso_path.read_text(encoding="utf-8"))
            if salvo.get("total") == len(falas):
                traducoes = {int(k): v for k, v in salvo["traducoes"].items()}
                guia_salvo = salvo.get("guia", "")
                print(f"Retomando: {len(traducoes)} falas já traduzidas.")
        except (json.JSONDecodeError, KeyError):
            pass

    try:
        tradutor = Tradutor(falas, args.esforco, not args.sem_guia)
    except ImportError:
        print("Instale a dependência:  pip install -r requirements.txt", file=sys.stderr)
        return 1

    trava_arquivo = threading.Lock()

    def salvar_progresso() -> None:
        with trava_arquivo:
            progresso_path.write_text(
                json.dumps({"total": len(falas), "guia": tradutor.guia,
                            "traducoes": traducoes}, ensure_ascii=False),
                encoding="utf-8",
            )

    inicio = time.time()
    try:
        # 1) guia de tradução (também "aquece" o cache com a legenda inteira)
        if not args.sem_guia:
            if guia_salvo:
                tradutor.guia = guia_salvo
            else:
                print("Lendo o filme inteiro e montando o guia de tradução...")
                tradutor.gerar_guia()
                salvar_progresso()
            print("\n--- Guia de tradução ---\n" + tradutor.guia + "\n------------------------\n")

        pendentes = [l for l in lotes if not all(i in traducoes for i in l)]
        feitos = len(lotes) - len(pendentes)

        def concluir(lote: list[int], resultado: dict[int, str]) -> None:
            nonlocal feitos
            traducoes.update(resultado)
            feitos += 1
            salvar_progresso()
            print(f"  ✓ lote {feitos}/{len(lotes)} (falas {lote[0]}-{lote[-1]})")

        # 2) primeiro lote sozinho para gravar o cache; depois em paralelo
        if pendentes:
            primeiro = pendentes.pop(0)
            concluir(primeiro, tradutor.traduzir_lote(primeiro))

        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
            futuros = {pool.submit(tradutor.traduzir_lote, l): l for l in pendentes}
            for fut in as_completed(futuros):
                concluir(futuros[fut], fut.result())

    except KeyboardInterrupt:
        print("\nInterrompido. O progresso foi salvo – rode o mesmo comando para continuar.")
        return 130
    except tradutor.anthropic.AuthenticationError:
        print("\nErro de autenticação. Rode `ant auth login` ou defina ANTHROPIC_API_KEY.",
              file=sys.stderr)
        return 1
    except TypeError as e:
        if "authentication method" not in str(e):
            raise
        print("\nNenhuma credencial da Anthropic encontrada. Rode `ant auth login` "
              "ou defina a variável ANTHROPIC_API_KEY.", file=sys.stderr)
        return 1
    except tradutor.anthropic.APIConnectionError:
        print("\nSem conexão com a API. Verifique a internet e rode de novo (o progresso foi salvo).",
              file=sys.stderr)
        return 1
    except tradutor.anthropic.APIStatusError as e:
        print(f"\nErro da API ({e.status_code}): {e.message}\nO progresso foi salvo.", file=sys.stderr)
        return 1
    except RuntimeError as e:
        print(f"\nErro: {e}\nO progresso foi salvo – rode de novo para tentar continuar.",
              file=sys.stderr)
        return 1

    saida.write_text(montar_srt(falas, traducoes), encoding="utf-8-sig" if args.bom else "utf-8",
                     newline="\r\n")  # CRLF: padrão do formato SRT, compatível com qualquer player
    progresso_path.unlink(missing_ok=True)

    u = tradutor.uso
    print(f"\nPronto! Legenda salva em: {saida}")
    print(f"Tempo: {time.time() - inicio:.0f}s | tokens – entrada {u['input']:,}, saída {u['output']:,}, "
          f"cache lido {u['cache_read']:,}, cache gravado {u['cache_write']:,}")
    print(f"Custo estimado: US$ {tradutor.custo_estimado():.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
