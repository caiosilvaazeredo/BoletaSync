"""Pipeline de conciliacao De-Para: Boletas x Notas de Corretagem."""
from __future__ import annotations

import argparse
import time

import config
from common import pasta_saida
from etapa1 import executar as etapa1
from etapa2 import executar as etapa2
from etapa3 import executar as etapa3
from etapa4 import executar as etapa4
from etapa5 import executar as etapa5
from etapa6 import executar as etapa6
from etapa7_final import executar as etapa7


def _formatar_tempo(segundos: float) -> str:
    m = int(segundos // 60)
    s = int(segundos % 60)
    return f"{m}min {s:02d}s" if m else f"{s}s"


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="De-Para: Boletas x Notas de Corretagem")
    p.add_argument("--tol-qty", type=float, default=config.TOL_QTY_PCT,
                   help=f"Tolerancia de quantidade em %% (default: {config.TOL_QTY_PCT})")
    p.add_argument("--tol-preco", type=float, default=config.TOL_PRECO_PCT,
                   help=f"Tolerancia de preco em %% (default: {config.TOL_PRECO_PCT})")
    p.add_argument("--tol-valor", type=float, default=config.TOL_VALOR_PCT,
                   help=f"Tolerancia de valor total em %% (default: {config.TOL_VALOR_PCT})")
    p.add_argument("--tol-zeragem", type=float, default=config.TOL_ZERAGEM_PCT,
                   help=f"Tolerancia de valor de zeragem em %% (default: {config.TOL_ZERAGEM_PCT})")
    return p.parse_args()


def main() -> None:
    args = _parse_args()
    # Injeta tolerancias do CLI no modulo config (etapas leem de la)
    config.TOL_QTY_PCT = args.tol_qty
    config.TOL_PRECO_PCT = args.tol_preco
    config.TOL_VALOR_PCT = args.tol_valor
    config.TOL_ZERAGEM_PCT = args.tol_zeragem

    inicio = time.perf_counter()
    print("=" * 55)
    print("  DE-PARA: BOLETAS x NOTAS DE CORRETAGEM")
    print("=" * 55)
    print(f"  Tolerancias: qty={args.tol_qty}%  preco={args.tol_preco}%  "
          f"valor={args.tol_valor}%  zeragem={args.tol_zeragem}%")

    pasta_saida()

    print("\n[Etapa 1] Preparacao dos dados")
    livro1, livro2 = etapa1()

    print("\n[Etapa 2] Filtragem por data e ticker")
    candidatos, _sem = etapa2(livro1, livro2)

    print("\n[Etapa 3] Logica de estoque (consumo sequencial)")
    matches, resumo, livro1_final = etapa3(candidatos, livro1, livro2)

    print("\n[Etapa 4] Validacao com tolerancia")
    resumo_tol = etapa4(resumo, matches)

    print("\n[Etapa 5] De-Para detalhado")
    depara = etapa5(matches, resumo_tol)

    print("\n[Etapa 6] Residuos")
    residuos = etapa6(livro1_final, resumo_tol)

    print("\n[Etapa 7] Consolidacao final")
    etapa7(depara, resumo_tol, residuos)

    print(f"\n{'=' * 55}")
    print(f"  Concluido em {_formatar_tempo(time.perf_counter() - inicio)}")
    print(f"{'=' * 55}")


if __name__ == "__main__":
    main()
