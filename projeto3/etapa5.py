"""Etapa 5: monta o De-Para detalhado (boleta x linhas do LIVRO1)
e o resumo por boleta, separando por status."""
from __future__ import annotations

import pandas as pd

from common import Qualidade, Status, barra, pasta_saida, salvar_excel, tick


COLS_RESUMO_EXPORT = [
    "l2_id",
    "qtd_consumida", "qtd_pendente",
    "preco_medio_calculado",
    "valor_zeragem", "data_zeragem", "valor_zeragem_calculado",
    "status", "status_tol", "qualidade",
    "diff_qty_abs", "diff_qty_pct",
    "diff_preco_abs", "diff_preco_pct",
    "diff_valor_abs", "diff_valor_pct",
    "diff_zeragem_abs", "diff_zeragem_pct",
    "valor_total_calculado", "valor_total_boleta",
]

ORDEM_DETALHE = [
    "boleta", "tipo", "data_boleta", "ticker", "bs",
    "qtd_boleta", "qtd_consumida", "qtd_pendente",
    "preco_medio_boleta", "preco_medio_calculado",
    "valor_zeragem", "valor_zeragem_calculado", "data_zeragem",
    "status_tol", "qualidade",
    "diff_qty_abs", "diff_qty_pct",
    "diff_preco_abs", "diff_preco_pct",
    "diff_valor_abs", "diff_valor_pct",
    "diff_zeragem_abs", "diff_zeragem_pct",
    "arquivo_pdf", "nr_nota", "pagina", "data_pregao",
    "codigo", "cv", "qtd_linha_original", "qtd_usada",
    "preco_ajuste", "valor_linha", "saldo_apos",
    "l2_id", "l1_id",
]

ORDEM_RESUMO = [
    "boleta", "tipo", "data", "ticker", "bs",
    "qtd_boleta", "qtd_consumida", "qtd_pendente",
    "num_linhas_consumidas",
    "preco_medio_boleta", "preco_medio_calculado",
    "valor_zeragem", "valor_zeragem_calculado", "data_zeragem",
    "valor_total_boleta", "valor_total_calculado",
    "status", "status_tol", "qualidade",
    "diff_qty_abs", "diff_qty_pct",
    "diff_preco_abs", "diff_preco_pct",
    "diff_valor_abs", "diff_valor_pct",
    "diff_zeragem_abs", "diff_zeragem_pct",
    "l2_id",
]


def _montar_detalhe(matches: pd.DataFrame, resumo_tol: pd.DataFrame) -> pd.DataFrame:
    """Junta matches com o resumo enriquecido, pronto para export linha a linha."""
    resumo_slim = resumo_tol[[c for c in COLS_RESUMO_EXPORT if c in resumo_tol.columns]]
    detalhe = matches.merge(resumo_slim, on="l2_id", how="left")
    detalhe["valor_linha"] = (detalhe["qtd_usada"] * detalhe["preco_ajuste"]).round(2)
    detalhe = detalhe.sort_values(["status_tol", "boleta", "data_boleta", "data_pregao", "l1_id"])
    return detalhe[[c for c in ORDEM_DETALHE if c in detalhe.columns]]


def _montar_resumo(resumo_tol: pd.DataFrame) -> pd.DataFrame:
    cols = [c for c in ORDEM_RESUMO if c in resumo_tol.columns]
    return resumo_tol[cols].sort_values(["status_tol", "qualidade", "data", "boleta"])


def executar(matches: pd.DataFrame, resumo_tol: pd.DataFrame) -> pd.DataFrame:
    with barra("Etapa 5", 3) as bar:
        tick(bar, "montando De-Para detalhado")
        detalhe = _montar_detalhe(matches, resumo_tol)

        tick(bar, "montando resumo por boleta")
        resumo = _montar_resumo(resumo_tol)

        eh_match = detalhe["status_tol"].isin([Status.MATCH, Status.MATCH_TOL])
        match_ok = detalhe[eh_match & (detalhe["qualidade"] == Qualidade.OK)]
        match_div = detalhe[eh_match & (detalhe["qualidade"] != Qualidade.OK)]
        parciais = detalhe[detalhe["status_tol"] == Status.PARCIAL]
        nao_enc = resumo[resumo["status_tol"] == Status.NAO_ENCONTRADO]

        caminho = pasta_saida() / "etapa5_depara.xlsx"
        salvar_excel(caminho, {
            "resumo": resumo,
            "match_ok": match_ok,
            "match_divergencia": match_div,
            "match_parcial": parciais,
            "nao_encontrado": nao_enc,
        })
        tick(bar, f"salvo -> {caminho}")

    print(f"\n  === De-Para Final ===")
    print(f"    resumo            : {len(resumo):>6,} boletas (todas)")
    print(f"    match_ok          : {len(match_ok):>6,} linhas  (MATCH sem divergencia)")
    print(f"    match_divergencia : {len(match_div):>6,} linhas  (MATCH com divergencias)")
    print(f"    match_parcial     : {len(parciais):>6,} linhas  (consumo incompleto)")
    print(f"    nao_encontrado    : {len(nao_enc):>6,} boletas (sem nenhum match)")
    return detalhe
