from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

try:
    from tqdm import tqdm
except ImportError:
    tqdm = None

PASTA_EXCELS = Path("excels")
ARQUIVO_LIVRO1 = PASTA_EXCELS / "LIVRO1.xlsx"
ARQUIVO_LIVRO2 = PASTA_EXCELS / "LIVRO2.xlsx"
ABA_LIVRO2 = "BI.BI-T"


def _converter_valor_br(serie: pd.Series) -> pd.Series:
    """Converte string no formato brasileiro ('13.584,00' ou '67,92') para float."""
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


def _carregar_livro1(caminho: Path) -> pd.DataFrame:
    df = pd.read_excel(caminho)

    df["data_pregao"] = pd.to_datetime(df["data_pregao"], format="%d/%m/%Y", errors="coerce")
    df["preco_ajuste"] = _converter_valor_br(df["preco_ajuste"])
    df["valor_operacao_ajuste"] = _converter_valor_br(df["valor_operacao_ajuste"])

    df = _limpar_strings(df)

    df["saldo_disponivel"] = df["quantidade"]
    df["l1_id"] = range(len(df))

    return df


def _carregar_livro2(caminho: Path) -> pd.DataFrame:
    df = pd.read_excel(caminho, sheet_name=ABA_LIVRO2)

    # Renomeia usando índice posicional para a coluna com acento (col 6)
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

    df["boleta"] = df["boleta"].astype(str).str.strip()
    df = _limpar_strings(df)
    df["l2_id"] = range(len(df))

    return df


def preparar_dados() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Carrega e padroniza LIVRO1 e LIVRO2 em paralelo. Retorna (livro1, livro2)."""
    with ThreadPoolExecutor(max_workers=2) as executor:
        fut1 = executor.submit(_carregar_livro1, ARQUIVO_LIVRO1)
        fut2 = executor.submit(_carregar_livro2, ARQUIVO_LIVRO2)
        livro1 = fut1.result()
        livro2 = fut2.result()

    return livro1, livro2


def _validar(livro1: pd.DataFrame, livro2: pd.DataFrame) -> None:
    erros = []

    if livro1["data_pregao"].isna().any():
        n = livro1["data_pregao"].isna().sum()
        erros.append(f"  [LIVRO1] {n} datas invalidas em 'data_pregao'")

    if livro1["preco_ajuste"].isna().any():
        n = livro1["preco_ajuste"].isna().sum()
        erros.append(f"  [LIVRO1] {n} valores invalidos em 'preco_ajuste'")

    if livro2["data"].isna().any():
        n = livro2["data"].isna().sum()
        erros.append(f"  [LIVRO2] {n} datas invalidas em 'data'")

    if erros:
        print("  Avisos de validacao:")
        for e in erros:
            print(e)


def _barra(descricao: str, total: int):
    if tqdm:
        return tqdm(
            total=total,
            desc=f"  {descricao}",
            unit="passo",
            bar_format="{l_bar}{bar:30}{r_bar}",
        )
    return None


def executar() -> tuple[pd.DataFrame, pd.DataFrame]:
    # 4 passos: carregar L1, carregar L2, validar, salvar Excel
    barra = _barra("Etapa 1", 4)

    def _tick(msg: str) -> None:
        if barra:
            barra.set_postfix_str(msg)
            barra.update(1)
        else:
            print(f"  {msg}")

    with ThreadPoolExecutor(max_workers=2) as executor:
        fut1 = executor.submit(_carregar_livro1, ARQUIVO_LIVRO1)
        fut2 = executor.submit(_carregar_livro2, ARQUIVO_LIVRO2)
        livro1 = fut1.result()
        _tick("LIVRO1 carregado")
        livro2 = fut2.result()
        _tick("LIVRO2 carregado")

    _validar(livro1, livro2)
    _tick("dados validados")

    pasta_saida = Path("saida")
    pasta_saida.mkdir(parents=True, exist_ok=True)
    caminho = pasta_saida / "etapa1_dados_padronizados.xlsx"
    with pd.ExcelWriter(caminho, engine="openpyxl") as writer:
        livro1.to_excel(writer, sheet_name="LIVRO1", index=False)
        livro2.to_excel(writer, sheet_name="LIVRO2", index=False)
    _tick(f"salvo -> {caminho}")

    if barra:
        barra.close()

    print(f"\n  LIVRO1: {len(livro1):,} linhas  |  LIVRO2: {len(livro2):,} linhas")
    return livro1, livro2
