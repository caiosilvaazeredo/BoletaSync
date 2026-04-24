from pathlib import Path

import pandas as pd

try:
    from tqdm import tqdm
except ImportError:
    tqdm = None

PASTA_SAIDA = Path("saida")

# ============================================================
# TOLERANCIAS (parametrizaveis)
# ============================================================
TOL_QTY_PCT: float = 2.0    # % maxima de diferenca de quantidade para upgrade PARCIAL -> MATCH_TOL
TOL_PRECO_PCT: float = 2.0  # % acima desta diferenca de preco -> flag DIVERGENCIA_PRECO
TOL_VALOR_PCT: float = 2.0  # % acima desta diferenca de valor -> flag DIVERGENCIA_VALOR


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


def _diff_pct(calculado: pd.Series, referencia: pd.Series) -> pd.Series:
    """Diferenca percentual (calculado - referencia) / referencia * 100."""
    return (calculado - referencia).div(referencia.abs()).mul(100)


def _calcular_diferencas(df: pd.DataFrame) -> pd.DataFrame:
    """Adiciona colunas de diferenca de quantidade, preco e valor."""

    # --- Quantidade ---
    df["diff_qty_abs"] = df["qtd_consumida"] - df["qtd_boleta"]
    df["diff_qty_pct"] = _diff_pct(df["qtd_consumida"], df["qtd_boleta"]).round(4)

    # --- Preco ---
    tem_preco = df["preco_medio_boleta"].notna() & df["preco_medio_calculado"].notna() & (df["preco_medio_boleta"] != 0)
    df["diff_preco_abs"] = (df["preco_medio_calculado"] - df["preco_medio_boleta"]).where(tem_preco)
    df["diff_preco_pct"] = _diff_pct(df["preco_medio_calculado"], df["preco_medio_boleta"]).where(tem_preco).round(4)

    # --- Valor total (qty * preco) ---
    df["valor_total_calculado"] = (df["qtd_consumida"] * df["preco_medio_calculado"]).round(2)
    df["valor_total_boleta"] = (df["qtd_boleta"] * df["preco_medio_boleta"]).round(2)
    tem_valor = df["valor_total_boleta"].notna() & (df["valor_total_boleta"] != 0)
    df["diff_valor_abs"] = (df["valor_total_calculado"] - df["valor_total_boleta"]).where(tem_valor)
    df["diff_valor_pct"] = _diff_pct(df["valor_total_calculado"], df["valor_total_boleta"]).where(tem_valor).round(4)

    return df


def _aplicar_tolerancia_status(df: pd.DataFrame) -> pd.DataFrame:
    """Recalcula status apos aplicar tolerancias configuradas."""

    status_tol = df["status"].copy()

    # Upgrade PARCIAL -> MATCH_TOL se diferenca de qty dentro da tolerancia
    mask_parcial = df["status"] == "PARCIAL"
    mask_dentro_tol = df["diff_qty_pct"].abs() <= TOL_QTY_PCT
    status_tol[mask_parcial & mask_dentro_tol] = "MATCH_TOL"

    df["status_tol"] = status_tol
    return df


def _calcular_qualidade(df: pd.DataFrame) -> pd.DataFrame:
    """Atribui um flag de qualidade a cada match baseado nas divergencias."""

    qualidade = pd.Series("OK", index=df.index)

    eh_match = df["status_tol"].isin(["MATCH", "MATCH_TOL"])

    div_preco = eh_match & (df["diff_preco_pct"].abs() > TOL_PRECO_PCT)
    div_valor = eh_match & (df["diff_valor_pct"].abs() > TOL_VALOR_PCT)

    # Prioridade: se tem ambas as divergencias, reporta as duas
    qualidade[div_preco & ~div_valor] = "DIV_PRECO"
    qualidade[~div_preco & div_valor] = "DIV_VALOR"
    qualidade[div_preco & div_valor] = "DIV_PRECO+VALOR"

    # Nao se aplica para nao-matches
    nao_match = ~eh_match
    qualidade[nao_match] = "-"

    df["qualidade"] = qualidade
    return df


def executar(
    resumo: pd.DataFrame,
) -> pd.DataFrame:
    """Etapa 4: aplica tolerancias e calcula divergencias sobre o resumo da etapa3.

    Retorna resumo enriquecido com colunas de validacao.
    """

    barra = _barra("Etapa 4", 4)

    _tick(barra, "calculando diferencas de qty, preco e valor")
    df = resumo.copy()
    df = _calcular_diferencas(df)

    _tick(barra, f"aplicando tolerancias (qty={TOL_QTY_PCT}%, preco={TOL_PRECO_PCT}%, valor={TOL_VALOR_PCT}%)")
    df = _aplicar_tolerancia_status(df)

    _tick(barra, "classificando qualidade dos matches")
    df = _calcular_qualidade(df)

    _tick(barra, "salvando Excel")
    PASTA_SAIDA.mkdir(parents=True, exist_ok=True)
    caminho = PASTA_SAIDA / "etapa4_validacao.xlsx"
    with pd.ExcelWriter(caminho, engine="openpyxl") as writer:
        # Aba principal: todos os resultados
        df.sort_values(["status_tol", "qualidade", "data", "boleta"]).to_excel(
            writer, sheet_name="validacao", index=False
        )
        # Aba de divergencias: apenas matches com problemas
        div = df[df["qualidade"].isin(["DIV_PRECO", "DIV_VALOR", "DIV_PRECO+VALOR"])]
        div.to_excel(writer, sheet_name="divergencias", index=False)

    if barra:
        barra.close()

    # Estatisticas
    print(f"\n  === Resultado apos tolerancias (qty={TOL_QTY_PCT}%, preco={TOL_PRECO_PCT}%) ===")
    ordem = ["MATCH", "MATCH_TOL", "PARCIAL", "NAO_ENCONTRADO", "QTD_INVALIDA"]
    for s in ordem:
        count = (df["status_tol"] == s).sum()
        if count == 0:
            continue
        pct = count / len(df) * 100
        print(f"    {s:16s}: {count:>6,}  ({pct:5.1f}%)")

    print()
    print(f"  === Qualidade dos matches (MATCH + MATCH_TOL) ===")
    matches_df = df[df["status_tol"].isin(["MATCH", "MATCH_TOL"])]
    for q, count in matches_df["qualidade"].value_counts().items():
        pct = count / len(matches_df) * 100
        print(f"    {q:20s}: {count:>6,}  ({pct:5.1f}%)")

    print(f"\n  {len(div):,} match(es) com divergencias -> aba 'divergencias'")
    print(f"  Salvo em: {caminho}")

    return df
