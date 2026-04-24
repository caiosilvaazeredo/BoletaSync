"""Etapa 1: carrega LIVRO1 (corretora) e LIVRO2 (boletas) e padroniza formatos."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from common import barra, pasta_saida, salvar_excel, tick
from config import (
    ABA_LIVRO2,
    ARQUIVO_LIVRO1,
    ARQUIVO_LIVRO2,
    COLS_LIVRO1_OBRIG,
    COLS_LIVRO2_OBRIG,
)


def _converter_valor_br(serie: pd.Series) -> pd.Series:
    """String no formato brasileiro ('13.584,00' ou '67,92') -> float."""
    if pd.api.types.is_numeric_dtype(serie):
        return serie.astype(float)
    return (
        serie.astype(str)
        .str.strip()
        .str.replace(r"\s", "", regex=True)
        .str.replace(".", "", regex=False)
        .str.replace(",", ".", regex=False)
        .pipe(pd.to_numeric, errors="coerce")
    )


def _limpar_strings(df: pd.DataFrame) -> pd.DataFrame:
    str_cols = df.select_dtypes(include="object").columns
    df[str_cols] = df[str_cols].apply(lambda c: c.str.strip())
    return df


def _validar_colunas(df: pd.DataFrame, obrigatorias: set[str], nome: str) -> None:
    faltando = obrigatorias - set(df.columns)
    if faltando:
        raise ValueError(f"{nome} sem colunas obrigatorias: {sorted(faltando)}")


def _carregar_livro1(caminho: Path) -> pd.DataFrame:
    df = pd.read_excel(caminho)

    df["data_pregao"] = pd.to_datetime(df["data_pregao"], format="%d/%m/%Y", errors="coerce")
    df["preco_ajuste"] = _converter_valor_br(df["preco_ajuste"])
    df["valor_operacao_ajuste"] = _converter_valor_br(df["valor_operacao_ajuste"])

    df = _limpar_strings(df)
    _validar_colunas(df, COLS_LIVRO1_OBRIG, "LIVRO1")

    df["saldo_disponivel"] = df["quantidade"]
    df["l1_id"] = range(len(df))
    return df


def _carregar_livro2(caminho: Path) -> pd.DataFrame:
    df = pd.read_excel(caminho, sheet_name=ABA_LIVRO2)

    # Renomeia por indice posicional (col 6 tem acento em "Preco Medio")
    colunas_novas = {
        df.columns[0]: "boleta",
        df.columns[1]: "tipo",
        df.columns[2]: "data",
        df.columns[3]: "bs",
        df.columns[4]: "ticker",
        df.columns[5]: "quantidade",
        df.columns[6]: "preco_medio",
        df.columns[7]: "valor_zeragem",
        df.columns[8]: "data_zeragem",
    }
    df = df.rename(columns=colunas_novas)

    # Cast defensivo: se a planilha vier com datas como texto ele nao quebra
    df["data"] = pd.to_datetime(df["data"], errors="coerce")
    df["data_zeragem"] = pd.to_datetime(df["data_zeragem"], errors="coerce")

    df["boleta"] = df["boleta"].astype(str).str.strip()
    df = _limpar_strings(df)
    _validar_colunas(df, COLS_LIVRO2_OBRIG, "LIVRO2")

    df["l2_id"] = range(len(df))
    return df


def _avisos_validacao(livro1: pd.DataFrame, livro2: pd.DataFrame) -> list[str]:
    avisos: list[str] = []
    if livro1["data_pregao"].isna().any():
        avisos.append(f"[LIVRO1] {livro1['data_pregao'].isna().sum()} datas invalidas em 'data_pregao'")
    if livro1["preco_ajuste"].isna().any():
        avisos.append(f"[LIVRO1] {livro1['preco_ajuste'].isna().sum()} valores invalidos em 'preco_ajuste'")
    if livro2["data"].isna().any():
        avisos.append(f"[LIVRO2] {livro2['data'].isna().sum()} datas invalidas em 'data'")
    return avisos


def executar() -> tuple[pd.DataFrame, pd.DataFrame]:
    with barra("Etapa 1", 4) as bar:
        with ThreadPoolExecutor(max_workers=2) as executor:
            fut1 = executor.submit(_carregar_livro1, ARQUIVO_LIVRO1)
            fut2 = executor.submit(_carregar_livro2, ARQUIVO_LIVRO2)
            livro1 = fut1.result()
            tick(bar, "LIVRO1 carregado")
            livro2 = fut2.result()
            tick(bar, "LIVRO2 carregado")

        avisos = _avisos_validacao(livro1, livro2)
        if avisos:
            print("  Avisos:")
            for a in avisos:
                print(f"    - {a}")
        tick(bar, "dados validados")

        caminho = pasta_saida() / "etapa1_dados_padronizados.xlsx"
        salvar_excel(caminho, {"LIVRO1": livro1, "LIVRO2": livro2})
        tick(bar, f"salvo -> {caminho}")

    print(f"\n  LIVRO1: {len(livro1):,} linhas  |  LIVRO2: {len(livro2):,} linhas")
    return livro1, livro2
