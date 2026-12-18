#!/usr/bin/env python3
"""
Tradutor de legendas .srt (inglês -> português do Brasil), pela linha de comando.

A interface gráfica é o tradutor.pyw; os dois usam o mesmo motor (tradutor/motor.py),
que roda um modelo de tradução no seu PC via Ollama: grátis, sem limite e offline.

Uso:
    python tradutor_srt.py filme.srt
    python tradutor_srt.py filme.srt -o filme.pt-BR.srt --lote 20
    python tradutor_srt.py filme.srt --modelo translategemma:4b
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from tradutor import motor
from tradutor.srt import ler_arquivo, parse_srt, saida_padrao


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")

    ap = argparse.ArgumentParser(
        description="Traduz legendas .srt do inglês para pt-BR de graça, com um modelo local (Ollama).")
    ap.add_argument("entrada", type=Path, help="arquivo .srt em inglês")
    ap.add_argument("-o", "--saida", type=Path, help="arquivo de saída (padrão: <nome>.pt-BR.srt)")
    ap.add_argument("--modelo", default=motor.MODELO_PADRAO,
                    help=f"modelo do Ollama (padrão {motor.MODELO_PADRAO})")
    ap.add_argument("--lote", type=int, default=20, help="falas por chamada (padrão 20)")
    ap.add_argument("--host", default=motor.HOST_PADRAO, help="endereço do Ollama")
    ap.add_argument("--bom", action="store_true", help="grava UTF-8 com BOM (TVs/players antigos)")
    ap.add_argument("--recomecar", action="store_true", help="ignora progresso salvo")
    ap.add_argument("--simular", action="store_true", help="só lê o arquivo e mostra estatísticas")
    args = ap.parse_args()

    if not args.entrada.exists():
        print(f"Arquivo não encontrado: {args.entrada}", file=sys.stderr)
        return 1
    saida = args.saida or saida_padrao(args.entrada)

    if args.simular:
        falas = parse_srt(ler_arquivo(args.entrada))
        print(f"Legenda: {args.entrada.name} – {len(falas)} falas")
        for f in falas[:5]:
            print(f"  [{f.id}] {f.tempo} | {f.texto!r}")
        return 0

    print(f"Legenda: {args.entrada.name} | modelo: {args.modelo} (local, gratuito)")

    def mostrar(p: motor.Progresso) -> None:
        resta = f"  (~{p.restante_s / 60:.0f} min restantes)" if p.restante_s is not None else ""
        print(f"  ✓ {p.feitas}/{p.total} falas{resta}", flush=True)

    try:
        r = motor.traduzir_arquivo(args.entrada, saida, modelo=args.modelo, host=args.host,
                                   lote=args.lote, bom=args.bom, recomecar=args.recomecar,
                                   progresso=mostrar)
    except KeyboardInterrupt:
        print("\nInterrompido. O progresso foi salvo – rode o mesmo comando para continuar.")
        return 130
    except motor.ErroOllama as e:
        print(f"\n{e}", file=sys.stderr)
        return 1
    except (ValueError, OSError) as e:
        print(f"\nErro: {e}\nO progresso foi salvo – rode de novo para continuar.", file=sys.stderr)
        return 1

    print(f"\nPronto! Legenda salva em: {r.saida}")
    print(f"Tempo: {r.segundos / 60:.1f} min | chamadas: {r.chamadas} | lotes refeitos: {r.refeitas}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
