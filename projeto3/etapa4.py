"""Etapa 4: valida quantidade, preco, valor total e valor de zeragem
com tolerancias configuraveis (ver config.py).

- Upgrade PARCIAL -> MATCH_TOL se qty dentro da tolerancia.
- Flags de qualidade: DIV_PRECO, DIV_VALOR, DIV_ZERAGEM, DIV_MULTIPLA, OK.
"""
from __future__ import annotations

import pandas as pd

from common import Qualidade, Status, barra, pasta_saida, salvar_excel, tick
from config import TOL_PRECO_PCT, TOL_QTY_PCT, TOL_VALOR_PCT, TOL_ZERAGEM_PCT


def _diff_pct(calc: pd.Series, ref: pd.Series) -> pd.Series:
    """Diferenca percentual segura: retorna NaN quando ref=0 ou NaN."""
    calc_num = pd.to_numeric(calc, errors="coerce")
    ref_num = pd.to_numeric(ref, errors="coerce")
    ref_safe = ref_num.where((ref_num != 0) & ref_num.notna())
    return (calc_num - ref_num).div(ref_safe.abs()).mul(100)


def _calcular_valor_zeragem(matches: pd.DataFrame) -> pd.DataFrame:
    """Soma qtd_usada * preco_ajuste das pernas de zeragem (data_pregao > data_boleta).

    Retorna um DataFrame indexado por l2_id com a coluna 'valor_zeragem_calculado'.
    Boletas sem perna de zeragem recebem NaN (nao validaveis).
    """
    if matches is None or matches.empty:
        return pd.DataFrame(columns=["l2_id", "valor_zeragem_calculado"])

    m = matches.copy()
    m["eh_zeragem"] = m["data_pregao"] > m["data_boleta"]
    zeragem = m[m["eh_zeragem"] & m["preco_ajuste"].notna()].copy()

    if zeragem.empty:
        return pd.DataFrame({"l2_id": m["l2_id"].unique(), "valor_zeragem_calculado": pd.NA})

    # valor_zeragem e preco medio ponderado das pernas de zeragem
    # (interpretacao: valor_zeragem da boleta e o preco medio de fechamento da posicao)
    zeragem["qv"] = zeragem["qtd_usada"] * zeragem["preco_ajuste"]
    agrupado = zeragem.groupby("l2_id").agg(
        soma_qv=("qv", "sum"),
        soma_q=("qtd_usada", "sum"),
    )
    agrupado["valor_zeragem_calculado"] = agrupado["soma_qv"] / agrupado["soma_q"]
    return agrupado[["valor_zeragem_calculado"]].reset_index()


def _calcular_diferencas(df: pd.DataFrame, zeragem_calc: pd.DataFrame) -> pd.DataFrame:
    # Quantidade
    df["diff_qty_abs"] = df["qtd_consumida"] - df["qtd_boleta"]
    df["diff_qty_pct"] = _diff_pct(df["qtd_consumida"], df["qtd_boleta"]).round(4)

    # Preco
    tem_preco = (
        df["preco_medio_boleta"].notna()
        & df["preco_medio_calculado"].notna()
        & (df["preco_medio_boleta"] != 0)
    )
    df["diff_preco_abs"] = (df["preco_medio_calculado"] - df["preco_medio_boleta"]).where(tem_preco)
    df["diff_preco_pct"] = _diff_pct(df["preco_medio_calculado"], df["preco_medio_boleta"]).where(tem_preco).round(4)

    # Valor total (qty * preco)
    df["valor_total_calculado"] = (df["qtd_consumida"] * df["preco_medio_calculado"]).round(2)
    df["valor_total_boleta"] = (df["qtd_boleta"] * df["preco_medio_boleta"]).round(2)
    tem_valor = df["valor_total_boleta"].notna() & (df["valor_total_boleta"] != 0)
    df["diff_valor_abs"] = (df["valor_total_calculado"] - df["valor_total_boleta"]).where(tem_valor)
    df["diff_valor_pct"] = _diff_pct(df["valor_total_calculado"], df["valor_total_boleta"]).where(tem_valor).round(4)

    # Valor de zeragem (boleta vs calculado a partir das pernas de zeragem)
    df = df.merge(zeragem_calc, on="l2_id", how="left")
    tem_zeragem = (
        df["valor_zeragem"].notna()
        & df["valor_zeragem_calculado"].notna()
        & (df["valor_zeragem"] != 0)
    )
    df["diff_zeragem_abs"] = (df["valor_zeragem_calculado"] - df["valor_zeragem"]).where(tem_zeragem)
    df["diff_zeragem_pct"] = _diff_pct(df["valor_zeragem_calculado"], df["valor_zeragem"]).where(tem_zeragem).round(4)

    return df


def _aplicar_tolerancia_status(df: pd.DataFrame) -> pd.DataFrame:
    mask_parcial = df["status"] == Status.PARCIAL
    mask_ok = df["diff_qty_pct"].abs() <= TOL_QTY_PCT
    df["status_tol"] = df["status"].where(~(mask_parcial & mask_ok), Status.MATCH_TOL)
    return df


def _calcular_qualidade(df: pd.DataFrame) -> pd.DataFrame:
    eh_match = df["status_tol"].isin([Status.MATCH, Status.MATCH_TOL])

    div_preco = eh_match & (df["diff_preco_pct"].abs() > TOL_PRECO_PCT)
    div_valor = eh_match & (df["diff_valor_pct"].abs() > TOL_VALOR_PCT)
    div_zerag = eh_match & (df["diff_zeragem_pct"].abs() > TOL_ZERAGEM_PCT)

    n_divs = div_preco.astype(int) + div_valor.astype(int) + div_zerag.astype(int)

    qualidade = pd.Series(Qualidade.OK, index=df.index)
    qualidade[n_divs >= 2] = Qualidade.DIV_MULTIPLA
    qualidade[(n_divs == 1) & div_preco] = Qualidade.DIV_PRECO
    qualidade[(n_divs == 1) & div_valor] = Qualidade.DIV_VALOR
    qualidade[(n_divs == 1) & div_zerag] = Qualidade.DIV_ZERAGEM
    qualidade[~eh_match] = Qualidade.NA

    df["qualidade"] = qualidade
    return df


def validar(resumo: pd.DataFrame, matches: pd.DataFrame) -> pd.DataFrame:
    """Logica pura. Retorna resumo enriquecido com diffs, status_tol e qualidade."""
    df = resumo.copy()
    zeragem_calc = _calcular_valor_zeragem(matches)
    df = _calcular_diferencas(df, zeragem_calc)
    df = _aplicar_tolerancia_status(df)
    df = _calcular_qualidade(df)
    return df


def executar(resumo: pd.DataFrame, matches: pd.DataFrame) -> pd.DataFrame:
    with barra("Etapa 4", 3) as bar:
        tick(bar, "calculando diferencas (qty, preco, valor, zeragem)")
        df = validar(resumo, matches)

        tick(bar, f"tolerancias qty={TOL_QTY_PCT}% preco={TOL_PRECO_PCT}% "
                  f"valor={TOL_VALOR_PCT}% zeragem={TOL_ZERAGEM_PCT}%")

        caminho = pasta_saida() / "etapa4_validacao.xlsx"
        div = df[df["qualidade"].isin(
            [Qualidade.DIV_PRECO, Qualidade.DIV_VALOR, Qualidade.DIV_ZERAGEM, Qualidade.DIV_MULTIPLA]
        )]
        salvar_excel(caminho, {
            "validacao": df.sort_values(["status_tol", "qualidade", "data", "boleta"]),
            "divergencias": div,
        })
        tick(bar, f"salvo -> {caminho}")

    _imprimir_stats(df)
    return df


def _imprimir_stats(df: pd.DataFrame) -> None:
    print(f"\n  === Resultado apos tolerancias ===")
    ordem = [Status.MATCH, Status.MATCH_TOL, Status.PARCIAL, Status.NAO_ENCONTRADO, Status.QTD_INVALIDA]
    for s in ordem:
        count = (df["status_tol"] == s).sum()
        if count == 0:
            continue
        pct = count / len(df) * 100
        print(f"    {str(s):16s}: {count:>6,}  ({pct:5.1f}%)")

    matches = df[df["status_tol"].isin([Status.MATCH, Status.MATCH_TOL])]
    if not matches.empty:
        print(f"\n  === Qualidade dos matches ===")
        for q, count in matches["qualidade"].value_counts().items():
            pct = count / len(matches) * 100
            print(f"    {str(q):20s}: {count:>6,}  ({pct:5.1f}%)")
