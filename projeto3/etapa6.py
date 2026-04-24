from pathlib import Path

import pandas as pd

try:
    from tqdm import tqdm
except ImportError:
    tqdm = None

PASTA_SAIDA = Path("saida")

EPSILON = 1e-9


def _barra(descricao: str, total: int):
    if tqdm:
        return tqdm(
            total=total,
            desc=f"  {descricao}",
            unit="passo",
            bar_format="{l_bar}{bar:30}{r_bar}",
        )
    return None


def _tick(barra, msg: str) -> None:
    if barra:
        barra.set_postfix_str(msg)
        barra.update(1)
    else:
        print(f"  {msg}")


def _residuos_livro1(livro1_final: pd.DataFrame) -> pd.DataFrame:
    """Linhas do LIVRO1 com saldo nao consumido, classificadas por tipo de residuo."""
    df = livro1_final.copy()
    df["qtd_consumida"] = df["quantidade"] - df["saldo_disponivel"]
    df["pct_consumido"] = (df["qtd_consumida"] / df["quantidade"] * 100).round(2)

    residuos = df[df["saldo_disponivel"] > EPSILON].copy()

    residuos["tipo_residuo"] = "PARCIALMENTE_CONSUMIDO"
    residuos.loc[
        (residuos["qtd_consumida"] <= EPSILON), "tipo_residuo"
    ] = "INTOCADO"

    colunas = [
        "tipo_residuo",
        "arquivo_pdf", "nr_nota", "pagina", "folha",
        "data_pregao", "codigo", "cv", "tipo_mercado",
        "quantidade", "qtd_consumida", "saldo_disponivel", "pct_consumido",
        "preco_ajuste", "valor_operacao_ajuste",
        "l1_id",
    ]
    colunas_existentes = [c for c in colunas if c in residuos.columns]
    return residuos[colunas_existentes].sort_values(["tipo_residuo", "data_pregao", "codigo"])


def _boletas_sem_match(resumo_tol: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Separa boletas NAO_ENCONTRADO e PARCIAL para revisao manual."""
    nao_enc = resumo_tol[resumo_tol["status_tol"] == "NAO_ENCONTRADO"].copy()
    parciais = resumo_tol[resumo_tol["status_tol"] == "PARCIAL"].copy()

    parciais["pct_consumido"] = (
        parciais["qtd_consumida"] / parciais["qtd_boleta"] * 100
    ).round(2)

    return (
        nao_enc.sort_values(["data", "boleta"]),
        parciais.sort_values(["pct_consumido", "data", "boleta"]),
    )


def _resumo_geral(livro1_final: pd.DataFrame, resumo_tol: pd.DataFrame) -> pd.DataFrame:
    """DataFrame de uma linha com as metricas consolidadas do pipeline."""
    total_l1 = livro1_final["quantidade"].sum()
    consumido_l1 = (livro1_final["quantidade"] - livro1_final["saldo_disponivel"]).sum()
    residuo_l1 = livro1_final["saldo_disponivel"].sum()

    total_boletas = len(resumo_tol)
    counts = resumo_tol["status_tol"].value_counts()

    linhas = [
        ("LIVRO1 - Total linhas", len(livro1_final)),
        ("LIVRO1 - Total quantidade", round(total_l1, 0)),
        ("LIVRO1 - Quantidade consumida", round(consumido_l1, 0)),
        ("LIVRO1 - Saldo residual", round(residuo_l1, 0)),
        ("LIVRO1 - % consumido", round(consumido_l1 / total_l1 * 100, 2) if total_l1 else 0),
        ("LIVRO1 - Linhas intocadas", (livro1_final["saldo_disponivel"] >= livro1_final["quantidade"] - EPSILON).sum()),
        ("LIVRO1 - Linhas partic. consumidas", ((livro1_final["saldo_disponivel"] > EPSILON) & (livro1_final["qtd_consumida"] > EPSILON)).sum()
         if "qtd_consumida" in livro1_final.columns else "-"),
        ("", ""),
        ("LIVRO2 - Total operacoes", total_boletas),
        ("LIVRO2 - MATCH", counts.get("MATCH", 0)),
        ("LIVRO2 - MATCH_TOL", counts.get("MATCH_TOL", 0)),
        ("LIVRO2 - PARCIAL", counts.get("PARCIAL", 0)),
        ("LIVRO2 - NAO_ENCONTRADO", counts.get("NAO_ENCONTRADO", 0)),
        ("LIVRO2 - QTD_INVALIDA", counts.get("QTD_INVALIDA", 0)),
        ("LIVRO2 - % com match (MATCH+TOL)", round(
            (counts.get("MATCH", 0) + counts.get("MATCH_TOL", 0)) / total_boletas * 100, 2
        ) if total_boletas else 0),
    ]

    return pd.DataFrame(linhas, columns=["metrica", "valor"])


def executar(
    livro1_final: pd.DataFrame,
    resumo_tol: pd.DataFrame,
) -> None:
    """Etapa 6: gera relatorio de residuos e boletas sem match."""

    barra = _barra("Etapa 6", 5)

    _tick(barra, "calculando residuos do LIVRO1")
    residuos_l1 = _residuos_livro1(livro1_final)

    _tick(barra, "separando boletas sem match e parciais")
    nao_enc, parciais = _boletas_sem_match(resumo_tol)

    _tick(barra, "montando resumo geral")
    # precisa de qtd_consumida no livro1_final para o resumo
    l1_com_consumo = livro1_final.copy()
    if "qtd_consumida" not in l1_com_consumo.columns:
        l1_com_consumo["qtd_consumida"] = l1_com_consumo["quantidade"] - l1_com_consumo["saldo_disponivel"]
    resumo_df = _resumo_geral(l1_com_consumo, resumo_tol)

    _tick(barra, "salvando Excel")
    PASTA_SAIDA.mkdir(parents=True, exist_ok=True)
    caminho = PASTA_SAIDA / "etapa6_residuos.xlsx"
    with pd.ExcelWriter(caminho, engine="openpyxl") as writer:
        resumo_df.to_excel(writer, sheet_name="resumo_geral", index=False)
        residuos_l1.to_excel(writer, sheet_name="livro1_residuos", index=False)
        nao_enc.to_excel(writer, sheet_name="boletas_nao_encontradas", index=False)
        parciais.to_excel(writer, sheet_name="boletas_parciais", index=False)

    if barra:
        barra.close()

    # Estatisticas
    intocadas = (residuos_l1["tipo_residuo"] == "INTOCADO").sum()
    parc_cons = (residuos_l1["tipo_residuo"] == "PARCIALMENTE_CONSUMIDO").sum()

    print(f"\n  === Residuos LIVRO1 ({len(residuos_l1):,} linhas com saldo) ===")
    print(f"    Intocadas            : {intocadas:>6,}")
    print(f"    Parcialmente consumidas: {parc_cons:>6,}")
    print(f"    Saldo total residual : {residuos_l1['saldo_disponivel'].sum():>12,.0f}")

    print(f"\n  === Boletas para revisao manual ===")
    print(f"    NAO_ENCONTRADO       : {len(nao_enc):>6,} boletas")
    print(f"    PARCIAL              : {len(parciais):>6,} boletas")

    print(f"\n  Salvo em: {caminho}")
