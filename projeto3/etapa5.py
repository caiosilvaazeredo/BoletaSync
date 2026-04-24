from pathlib import Path

import pandas as pd

try:
    from tqdm import tqdm
except ImportError:
    tqdm = None

PASTA_SAIDA = Path("saida")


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


def _montar_detalhe(matches: pd.DataFrame, resumo_tol: pd.DataFrame) -> pd.DataFrame:
    """Junta matches com resumo_tol para gerar o De-Para linha a linha."""

    cols_resumo = [
        "l2_id",
        "qtd_consumida", "qtd_pendente",
        "preco_medio_calculado",
        "valor_zeragem", "data_zeragem",
        "status", "status_tol", "qualidade",
        "diff_qty_abs", "diff_qty_pct",
        "diff_preco_abs", "diff_preco_pct",
        "diff_valor_abs", "diff_valor_pct",
        "valor_total_calculado", "valor_total_boleta",
    ]
    resumo_slim = resumo_tol[[c for c in cols_resumo if c in resumo_tol.columns]]

    detalhe = matches.merge(resumo_slim, on="l2_id", how="left")

    detalhe["valor_linha"] = (detalhe["qtd_usada"] * detalhe["preco_ajuste"]).round(2)

    detalhe = detalhe.sort_values(
        ["status_tol", "boleta", "data_boleta", "data_pregao", "l1_id"],
    )

    ordem = [
        "boleta", "tipo", "data_boleta", "ticker", "bs",
        "qtd_boleta", "qtd_consumida", "qtd_pendente",
        "preco_medio_boleta", "preco_medio_calculado",
        "valor_zeragem", "data_zeragem",
        "status_tol", "qualidade",
        "diff_qty_abs", "diff_qty_pct",
        "diff_preco_abs", "diff_preco_pct",
        "diff_valor_abs", "diff_valor_pct",
        "arquivo_pdf", "nr_nota", "pagina", "data_pregao",
        "codigo", "cv", "qtd_linha_original", "qtd_usada",
        "preco_ajuste", "valor_linha", "saldo_apos",
        "l2_id", "l1_id",
    ]
    ordem_existente = [c for c in ordem if c in detalhe.columns]
    return detalhe[ordem_existente]


def _montar_resumo(resumo_tol: pd.DataFrame) -> pd.DataFrame:
    """Resumo por boleta (todas as operacoes)."""
    ordem = [
        "boleta", "tipo", "data", "ticker", "bs",
        "qtd_boleta", "qtd_consumida", "qtd_pendente",
        "num_linhas_consumidas",
        "preco_medio_boleta", "preco_medio_calculado",
        "valor_zeragem", "data_zeragem",
        "valor_total_boleta", "valor_total_calculado",
        "status", "status_tol", "qualidade",
        "diff_qty_abs", "diff_qty_pct",
        "diff_preco_abs", "diff_preco_pct",
        "diff_valor_abs", "diff_valor_pct",
        "l2_id",
    ]
    ordem_existente = [c for c in ordem if c in resumo_tol.columns]
    return resumo_tol[ordem_existente].sort_values(
        ["status_tol", "qualidade", "data", "boleta"]
    )


def executar(
    matches: pd.DataFrame,
    resumo_tol: pd.DataFrame,
) -> pd.DataFrame:
    """Etapa 5: gera o Excel De-Para final com detalhe e resumo por boleta."""

    barra = _barra("Etapa 5", 4)

    _tick(barra, "montando De-Para detalhado (boleta x linha LIVRO1)")
    detalhe = _montar_detalhe(matches, resumo_tol)

    _tick(barra, "montando resumo por boleta")
    resumo = _montar_resumo(resumo_tol)

    _tick(barra, "separando abas por status")
    match_ok  = detalhe[detalhe["status_tol"].isin(["MATCH", "MATCH_TOL"]) & (detalhe["qualidade"] == "OK")]
    match_div = detalhe[detalhe["status_tol"].isin(["MATCH", "MATCH_TOL"]) & (detalhe["qualidade"] != "OK")]
    parciais  = detalhe[detalhe["status_tol"] == "PARCIAL"]
    nao_enc   = resumo[resumo["status_tol"] == "NAO_ENCONTRADO"]

    _tick(barra, "salvando Excel")
    PASTA_SAIDA.mkdir(parents=True, exist_ok=True)
    caminho = PASTA_SAIDA / "etapa5_depara.xlsx"
    with pd.ExcelWriter(caminho, engine="openpyxl") as writer:
        resumo.to_excel(writer, sheet_name="resumo", index=False)
        match_ok.to_excel(writer, sheet_name="match_ok", index=False)
        match_div.to_excel(writer, sheet_name="match_divergencia", index=False)
        parciais.to_excel(writer, sheet_name="match_parcial", index=False)
        nao_enc.to_excel(writer, sheet_name="nao_encontrado", index=False)

    if barra:
        barra.close()

    print(f"\n  === De-Para Final ===")
    print(f"    resumo            : {len(resumo):>6,} boletas (todas)")
    print(f"    match_ok          : {len(match_ok):>6,} linhas  (MATCH sem divergencia)")
    print(f"    match_divergencia : {len(match_div):>6,} linhas  (MATCH com div. de preco/valor)")
    print(f"    match_parcial     : {len(parciais):>6,} linhas  (consumo incompleto)")
    print(f"    nao_encontrado    : {len(nao_enc):>6,} boletas (sem nenhum match)")
    print(f"  Salvo em: {caminho}")

    return detalhe
