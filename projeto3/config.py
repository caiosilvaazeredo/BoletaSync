"""Parametros ajustaveis do pipeline de conciliacao.

Editaveis pelo operador sem tocar no codigo das etapas.
"""
from __future__ import annotations

from pathlib import Path

# ------------------------------------------------------------------
# Caminhos
# ------------------------------------------------------------------
PASTA_EXCELS: Path = Path("excels")
PASTA_SAIDA: Path = Path("saida")

ARQUIVO_LIVRO1: Path = PASTA_EXCELS / "LIVRO1.xlsx"
ARQUIVO_LIVRO2: Path = PASTA_EXCELS / "LIVRO2.xlsx"
ABA_LIVRO2: str = "BI.BI-T"

ARQUIVO_FINAL: Path = PASTA_SAIDA / "DE_PARA_FINAL.xlsx"

# ------------------------------------------------------------------
# Tolerancias (% sobre o valor de referencia)
# ------------------------------------------------------------------
TOL_QTY_PCT: float = 2.0      # upgrade PARCIAL -> MATCH_TOL
TOL_PRECO_PCT: float = 2.0    # flag DIV_PRECO
TOL_VALOR_PCT: float = 2.0    # flag DIV_VALOR
TOL_ZERAGEM_PCT: float = 2.0  # flag DIV_ZERAGEM

# ------------------------------------------------------------------
# Colunas obrigatorias (validadas na etapa 1)
# ------------------------------------------------------------------
COLS_LIVRO1_OBRIG: set[str] = {
    "arquivo_pdf", "nr_nota", "data_pregao", "cv", "codigo",
    "quantidade", "preco_ajuste",
}

COLS_LIVRO2_OBRIG: set[str] = {
    "boleta", "data", "bs", "ticker", "quantidade",
    "preco_medio", "valor_zeragem", "data_zeragem",
}
