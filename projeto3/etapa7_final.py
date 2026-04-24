"""Etapa 7: consolida o resultado num unico Excel DE_PARA_FINAL.xlsx.

Esta e a ENTREGA OFICIAL do pipeline. Os arquivos etapa1_...xlsx ate
etapa6_...xlsx servem apenas como auditoria intermediaria.
"""
from __future__ import annotations

import pandas as pd

from common import Qualidade, Status, barra, salvar_excel, tick
from config import (
    ARQUIVO_FINAL,
    TOL_PRECO_PCT,
    TOL_QTY_PCT,
    TOL_VALOR_PCT,
    TOL_ZERAGEM_PCT,
)


def _parametros_df() -> pd.DataFrame:
    return pd.DataFrame({
        "parametro": [
            "TOL_QTY_PCT", "TOL_PRECO_PCT", "TOL_VALOR_PCT", "TOL_ZERAGEM_PCT",
        ],
        "valor_percentual": [
            TOL_QTY_PCT, TOL_PRECO_PCT, TOL_VALOR_PCT, TOL_ZERAGEM_PCT,
        ],
        "descricao": [
            "Upgrade PARCIAL -> MATCH_TOL se |diff| <= tol",
            "Flag DIV_PRECO se |diff| > tol",
            "Flag DIV_VALOR se |diff| > tol",
            "Flag DIV_ZERAGEM se |diff| > tol",
        ],
    })


def executar(
    depara: pd.DataFrame,
    resumo_tol: pd.DataFrame,
    residuos: dict[str, pd.DataFrame],
) -> None:
    """Gera o DE_PARA_FINAL.xlsx consolidando tudo."""
    with barra("Etapa 7", 2) as bar:
        tick(bar, "consolidando abas")

        eh_match = depara["status_tol"].isin([Status.MATCH, Status.MATCH_TOL])
        match_ok = depara[eh_match & (depara["qualidade"] == Qualidade.OK)]
        match_div = depara[eh_match & (depara["qualidade"] != Qualidade.OK)]
        parciais = depara[depara["status_tol"] == Status.PARCIAL]

        abas = {
            "Resumo": residuos["resumo_geral"],
            "Parametros": _parametros_df(),
            "De-Para (Match OK)": match_ok,
            "De-Para (Divergencias)": match_div,
            "De-Para (Parcial)": parciais,
            "Boletas sem Match": residuos["boletas_nao_encontradas"],
            "Boletas Parciais": residuos["boletas_parciais"],
            "LIVRO1 Residuos": residuos["livro1_residuos"],
            "Resumo por Boleta": resumo_tol.sort_values(
                ["status_tol", "qualidade", "data", "boleta"]
            ),
        }

        salvar_excel(ARQUIVO_FINAL, abas)
        tick(bar, f"salvo -> {ARQUIVO_FINAL}")

    print(f"\n  === ENTREGA FINAL ===")
    print(f"  {ARQUIVO_FINAL}")
    for nome, df in abas.items():
        print(f"    {nome:28s}: {len(df):>6,} linhas")
