from pathlib import Path

import pandas as pd

try:
    from tqdm import tqdm
except ImportError:
    tqdm = None

PASTA_SAIDA = Path("saida")

# Mapeamento LIVRO2 (B/S) -> LIVRO1 (C/V)
_MAP_BS = {"B": "C", "S": "V"}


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


def _normalizar(livro1: pd.DataFrame, livro2: pd.DataFrame):
    """Normaliza tickers e mapeia B/S -> C/V."""
    l1 = livro1.copy()
    l2 = livro2.copy()

    l1["codigo"] = l1["codigo"].str.strip().str.upper()
    l2["ticker"] = l2["ticker"].str.strip().str.upper()

    # bs pode ter minusculas (ex: 's')
    l2["bs"] = l2["bs"].str.strip().str.upper()
    l2["cv_mapeado"] = l2["bs"].map(_MAP_BS)

    return l1, l2


def _cruzar(l1: pd.DataFrame, l2: pd.DataFrame) -> pd.DataFrame:
    """Merge entre boletas e linhas do LIVRO1 por ticker e C/V."""
    l2_merge = l2.rename(columns={"quantidade": "qtd_boleta"})

    candidatos = l2_merge.merge(
        l1,
        left_on=["ticker", "cv_mapeado"],
        right_on=["codigo", "cv"],
        suffixes=("_boleta", "_linha"),
    )
    return candidatos


def _filtrar_datas(candidatos: pd.DataFrame) -> pd.DataFrame:
    """Mantem apenas linhas do LIVRO1 dentro da janela temporal da boleta."""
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


def executar(livro1: pd.DataFrame, livro2: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    barra = _barra("Etapa 2", 5)

    _tick(barra, "normalizando dados")
    l1, l2 = _normalizar(livro1, livro2)

    _tick(barra, "cruzando ticker e C/V")
    candidatos_brutos = _cruzar(l1, l2)

    _tick(barra, "aplicando janela temporal")
    candidatos = _filtrar_datas(candidatos_brutos)

    _tick(barra, "identificando boletas sem candidatos")
    ids_com_match = set(candidatos["l2_id"].unique())
    sem_candidatos = l2[~l2["l2_id"].isin(ids_com_match)].drop(columns=["cv_mapeado"]).copy()

    _tick(barra, "salvando Excel")
    PASTA_SAIDA.mkdir(parents=True, exist_ok=True)
    caminho = PASTA_SAIDA / "etapa2_candidatos.xlsx"
    with pd.ExcelWriter(caminho, engine="openpyxl") as writer:
        candidatos.to_excel(writer, sheet_name="candidatos", index=False)
        sem_candidatos.to_excel(writer, sheet_name="sem_candidatos", index=False)

    if barra:
        barra.close()

    print(f"\n  Candidatos encontrados : {len(candidatos):,} pares (boleta x linha)")
    print(f"  Boletas sem candidatos : {sem_candidatos['boleta'].nunique():,} boletas "
          f"({len(sem_candidatos):,} linhas)")
    print(f"  Salvo em: {caminho}")

    return candidatos, sem_candidatos
