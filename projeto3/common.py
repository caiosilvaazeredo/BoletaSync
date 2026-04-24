"""Helpers compartilhados entre as etapas."""
from __future__ import annotations

from contextlib import contextmanager
from enum import StrEnum
from pathlib import Path
from typing import Iterator

import pandas as pd

try:
    from tqdm import tqdm
except ImportError:
    tqdm = None

from config import PASTA_SAIDA

EPSILON: float = 1e-9

# Mapeamento Buy/Sell (LIVRO2) -> Compra/Venda (LIVRO1)
MAP_BS: dict[str, str] = {"B": "C", "S": "V"}


class Status(StrEnum):
    MATCH = "MATCH"
    MATCH_TOL = "MATCH_TOL"
    PARCIAL = "PARCIAL"
    NAO_ENCONTRADO = "NAO_ENCONTRADO"
    QTD_INVALIDA = "QTD_INVALIDA"


class Qualidade(StrEnum):
    OK = "OK"
    DIV_PRECO = "DIV_PRECO"
    DIV_VALOR = "DIV_VALOR"
    DIV_ZERAGEM = "DIV_ZERAGEM"
    DIV_MULTIPLA = "DIV_MULTIPLA"
    NA = "-"


@contextmanager
def barra(descricao: str, total: int) -> Iterator:
    """Barra de progresso tqdm com fallback para print simples."""
    if tqdm:
        bar = tqdm(
            total=total,
            desc=f"  {descricao}",
            unit="passo",
            bar_format="{l_bar}{bar:30}{r_bar}",
        )
        try:
            yield bar
        finally:
            bar.close()
    else:
        class _Fake:
            def update(self, n=1): pass
            def set_postfix_str(self, s): print(f"  {s}")
        yield _Fake()


def tick(bar, msg: str) -> None:
    if bar is None:
        print(f"  {msg}")
        return
    bar.set_postfix_str(msg)
    bar.update(1)


def salvar_excel(caminho: Path, abas: dict[str, pd.DataFrame]) -> None:
    """Escreve um dict {nome_aba: df} num xlsx. Abas vazias viram placeholder."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(caminho, engine="openpyxl") as writer:
        for nome, df in abas.items():
            if df is None or df.empty:
                pd.DataFrame({"info": [f"sem dados em '{nome}'"]}).to_excel(
                    writer, sheet_name=nome, index=False
                )
            else:
                df.to_excel(writer, sheet_name=nome, index=False)


def pasta_saida() -> Path:
    PASTA_SAIDA.mkdir(parents=True, exist_ok=True)
    return PASTA_SAIDA
