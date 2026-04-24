"""Etapa 2: filtra linhas do LIVRO1 candidatas a cada boleta do LIVRO2.

Cruza por ticker + B/S (mapeado para C/V) e aplica janela temporal
[data, data_zeragem] (ou data == data_pregao se nao houver zeragem).
"""
from __future__ import annotations

import pandas as pd

from common import MAP_BS, barra, pasta_saida, salvar_excel, tick


def _normalizar(livro1: pd.DataFrame, livro2: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    l1 = livro1.copy()
    l2 = livro2.copy()
    l1["codigo"] = l1["codigo"].str.strip().str.upper()
    l2["ticker"] = l2["ticker"].str.strip().str.upper()
    l2["bs"] = l2["bs"].str.strip().str.upper()
    l2["cv_mapeado"] = l2["bs"].map(MAP_BS)
    return l1, l2


def _cruzar_por_ticker_cv(l1: pd.DataFrame, l2: pd.DataFrame) -> pd.DataFrame:
    l2_merge = l2.rename(columns={"quantidade": "qtd_boleta"})
    return l2_merge.merge(
        l1,
        left_on=["ticker", "cv_mapeado"],
        right_on=["codigo", "cv"],
        suffixes=("_boleta", "_linha"),
    )


def _filtrar_janela_temporal(candidatos: pd.DataFrame) -> pd.DataFrame:
    com_zeragem = candidatos["data_zeragem"].notna()
    mask = (
        (com_zeragem
         & (candidatos["data_pregao"] >= candidatos["data"])
         & (candidatos["data_pregao"] <= candidatos["data_zeragem"]))
        |
        (~com_zeragem
         & (candidatos["data_pregao"] == candidatos["data"]))
    )
    return candidatos[mask].copy()


def filtrar(livro1: pd.DataFrame, livro2: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Logica pura (sem I/O). Retorna (candidatos, boletas_sem_candidatos)."""
    l1, l2 = _normalizar(livro1, livro2)
    brutos = _cruzar_por_ticker_cv(l1, l2)
    candidatos = _filtrar_janela_temporal(brutos)

    com_match = set(candidatos["l2_id"].unique())
    sem = l2[~l2["l2_id"].isin(com_match)].drop(columns=["cv_mapeado"]).copy()
    return candidatos, sem


def executar(livro1: pd.DataFrame, livro2: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    with barra("Etapa 2", 3) as bar:
        tick(bar, "normalizando, cruzando e aplicando janela temporal")
        candidatos, sem = filtrar(livro1, livro2)

        tick(bar, "identificando boletas sem candidatos")

        caminho = pasta_saida() / "etapa2_candidatos.xlsx"
        salvar_excel(caminho, {"candidatos": candidatos, "sem_candidatos": sem})
        tick(bar, f"salvo -> {caminho}")

    print(f"\n  Candidatos encontrados : {len(candidatos):,} pares (boleta x linha)")
    print(f"  Boletas sem candidatos : {sem['boleta'].nunique():,} boletas ({len(sem):,} linhas)")
    return candidatos, sem
