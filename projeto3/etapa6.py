"""Etapa 6: residuos do LIVRO1 (linhas nao consumidas) e boletas sem match."""
from __future__ import annotations

import pandas as pd

from common import EPSILON, Status, barra, pasta_saida, salvar_excel, tick


COLS_RESIDUO_L1 = [
    "tipo_residuo",
    "arquivo_pdf", "nr_nota", "pagina", "folha",
    "data_pregao", "codigo", "cv", "tipo_mercado",
    "quantidade", "qtd_consumida", "saldo_disponivel", "pct_consumido",
    "preco_ajuste", "valor_operacao_ajuste",
    "l1_id",
]


def residuos_livro1(livro1_final: pd.DataFrame) -> pd.DataFrame:
    df = livro1_final.copy()
    df["qtd_consumida"] = df["quantidade"] - df["saldo_disponivel"]
    df["pct_consumido"] = (df["qtd_consumida"] / df["quantidade"] * 100).round(2)

    residuos = df[df["saldo_disponivel"] > EPSILON].copy()
    residuos["tipo_residuo"] = "PARCIALMENTE_CONSUMIDO"
    residuos.loc[residuos["qtd_consumida"] <= EPSILON, "tipo_residuo"] = "INTOCADO"

    cols = [c for c in COLS_RESIDUO_L1 if c in residuos.columns]
    return residuos[cols].sort_values(["tipo_residuo", "data_pregao", "codigo"])


def boletas_sem_match(resumo_tol: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    nao_enc = resumo_tol[resumo_tol["status_tol"] == Status.NAO_ENCONTRADO].copy()
    parciais = resumo_tol[resumo_tol["status_tol"] == Status.PARCIAL].copy()

    if not parciais.empty:
        parciais["pct_consumido"] = (
            parciais["qtd_consumida"] / parciais["qtd_boleta"] * 100
        ).round(2)

    return (
        nao_enc.sort_values(["data", "boleta"]),
        parciais.sort_values(["pct_consumido", "data", "boleta"]) if not parciais.empty else parciais,
    )


def resumo_geral(livro1_final: pd.DataFrame, resumo_tol: pd.DataFrame) -> pd.DataFrame:
    l1 = livro1_final.copy()
    if "qtd_consumida" not in l1.columns:
        l1["qtd_consumida"] = l1["quantidade"] - l1["saldo_disponivel"]

    total_l1 = l1["quantidade"].sum()
    consumido = l1["saldo_disponivel"].rsub(l1["quantidade"]).sum()
    residuo = l1["saldo_disponivel"].sum()

    counts = resumo_tol["status_tol"].value_counts()
    total_b = len(resumo_tol)

    def g(s): return int(counts.get(s, 0))

    linhas = [
        ("LIVRO1 - Total linhas", len(l1)),
        ("LIVRO1 - Total quantidade", round(total_l1, 0)),
        ("LIVRO1 - Quantidade consumida", round(consumido, 0)),
        ("LIVRO1 - Saldo residual", round(residuo, 0)),
        ("LIVRO1 - % consumido", round(consumido / total_l1 * 100, 2) if total_l1 else 0),
        ("LIVRO1 - Linhas intocadas",
         int((l1["saldo_disponivel"] >= l1["quantidade"] - EPSILON).sum())),
        ("LIVRO1 - Linhas parcialmente consumidas",
         int(((l1["saldo_disponivel"] > EPSILON) & (l1["qtd_consumida"] > EPSILON)).sum())),
        ("", ""),
        ("LIVRO2 - Total operacoes", total_b),
        ("LIVRO2 - MATCH", g(Status.MATCH)),
        ("LIVRO2 - MATCH_TOL", g(Status.MATCH_TOL)),
        ("LIVRO2 - PARCIAL", g(Status.PARCIAL)),
        ("LIVRO2 - NAO_ENCONTRADO", g(Status.NAO_ENCONTRADO)),
        ("LIVRO2 - QTD_INVALIDA", g(Status.QTD_INVALIDA)),
        ("LIVRO2 - % com match (MATCH+TOL)",
         round((g(Status.MATCH) + g(Status.MATCH_TOL)) / total_b * 100, 2) if total_b else 0),
    ]
    return pd.DataFrame(linhas, columns=["metrica", "valor"])


def executar(livro1_final: pd.DataFrame, resumo_tol: pd.DataFrame) -> dict[str, pd.DataFrame]:
    with barra("Etapa 6", 3) as bar:
        tick(bar, "calculando residuos do LIVRO1 e boletas sem match")
        residuos_l1 = residuos_livro1(livro1_final)
        nao_enc, parciais = boletas_sem_match(resumo_tol)

        tick(bar, "montando resumo geral")
        resumo = resumo_geral(livro1_final, resumo_tol)

        caminho = pasta_saida() / "etapa6_residuos.xlsx"
        salvar_excel(caminho, {
            "resumo_geral": resumo,
            "livro1_residuos": residuos_l1,
            "boletas_nao_encontradas": nao_enc,
            "boletas_parciais": parciais,
        })
        tick(bar, f"salvo -> {caminho}")

    intocadas = (residuos_l1["tipo_residuo"] == "INTOCADO").sum() if not residuos_l1.empty else 0
    parc = (residuos_l1["tipo_residuo"] == "PARCIALMENTE_CONSUMIDO").sum() if not residuos_l1.empty else 0

    print(f"\n  === Residuos LIVRO1 ({len(residuos_l1):,} linhas com saldo) ===")
    print(f"    Intocadas              : {intocadas:>6,}")
    print(f"    Parcialmente consumidas: {parc:>6,}")
    if not residuos_l1.empty:
        print(f"    Saldo total residual   : {residuos_l1['saldo_disponivel'].sum():>12,.0f}")
    print(f"\n  === Boletas para revisao manual ===")
    print(f"    NAO_ENCONTRADO         : {len(nao_enc):>6,} boletas")
    print(f"    PARCIAL                : {len(parciais):>6,} boletas")

    return {
        "resumo_geral": resumo,
        "livro1_residuos": residuos_l1,
        "boletas_nao_encontradas": nao_enc,
        "boletas_parciais": parciais,
    }
