"""Etapa 3: consumo sequencial do estoque do LIVRO1 por cada boleta do LIVRO2.

Boletas sao processadas em ordem FIFO (data, l2_id). Para cada boleta, as
linhas candidatas sao consumidas em ordem (data_pregao, l1_id) ate cobrir
a quantidade da boleta. Consumo parcial e permitido; saldo ja usado nao
pode ser reutilizado.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

try:
    from tqdm import tqdm
except ImportError:
    tqdm = None

from common import EPSILON, Status, pasta_saida, salvar_excel


@dataclass
class ResultadoEtapa3:
    matches: pd.DataFrame
    resumo: pd.DataFrame
    livro1_final: pd.DataFrame


def _indexar_candidatos(candidatos: pd.DataFrame) -> dict:
    """Agrupa candidatos por l2_id, em ordem de consumo (data_pregao, l1_id)."""
    ordenados = candidatos.sort_values(["data_pregao", "l1_id"])
    grupos: dict = {}
    for row in ordenados.itertuples(index=False):
        grupos.setdefault(row.l2_id, []).append(row)
    return grupos


def _preco_medio_ponderado(matches: list[dict]) -> float | None:
    validos = [(m["qtd_usada"], m["preco_ajuste"])
               for m in matches if pd.notna(m["preco_ajuste"])]
    if not validos:
        return None
    soma_qv = sum(q * p for q, p in validos)
    soma_q = sum(q for q, _ in validos)
    return soma_qv / soma_q if soma_q > 0 else None


def _definir_status(qtd_boleta: float, qtd_consumida: float) -> str:
    pendente = float(qtd_boleta) - qtd_consumida
    if qtd_consumida <= EPSILON:
        return Status.NAO_ENCONTRADO
    if pendente <= EPSILON:
        return Status.MATCH
    return Status.PARCIAL


def _consumir(bol, cands: list, estoque: dict) -> list[dict]:
    qtd_pendente = float(bol.quantidade)
    matches: list[dict] = []

    for cand in cands:
        if qtd_pendente <= EPSILON:
            break
        saldo = estoque.get(cand.l1_id, 0.0)
        if saldo <= EPSILON:
            continue

        qtd_usada = min(saldo, qtd_pendente)
        estoque[cand.l1_id] = saldo - qtd_usada
        qtd_pendente -= qtd_usada

        matches.append({
            "l2_id": bol.l2_id,
            "boleta": bol.boleta,
            "tipo": bol.tipo,
            "data_boleta": bol.data,
            "data_zeragem": bol.data_zeragem,
            "ticker": bol.ticker,
            "bs": bol.bs,
            "qtd_boleta": bol.quantidade,
            "preco_medio_boleta": bol.preco_medio,
            "valor_zeragem_boleta": bol.valor_zeragem,
            "l1_id": cand.l1_id,
            "arquivo_pdf": cand.arquivo_pdf,
            "nr_nota": cand.nr_nota,
            "pagina": cand.pagina,
            "data_pregao": cand.data_pregao,
            "codigo": cand.codigo,
            "cv": cand.cv,
            "qtd_linha_original": cand.quantidade,
            "qtd_usada": qtd_usada,
            "saldo_apos": estoque[cand.l1_id],
            "preco_ajuste": cand.preco_ajuste,
        })

    return matches


def _linha_resumo(bol, qtd_consumida: float, num_linhas: int,
                  preco_calc: float | None, status: str) -> dict:
    qtd_pendente = None
    if pd.notna(bol.quantidade):
        qtd_pendente = max(0.0, float(bol.quantidade) - qtd_consumida)
    return {
        "l2_id": bol.l2_id,
        "boleta": bol.boleta,
        "tipo": bol.tipo,
        "data": bol.data,
        "ticker": bol.ticker,
        "bs": bol.bs,
        "qtd_boleta": bol.quantidade,
        "qtd_consumida": qtd_consumida,
        "qtd_pendente": qtd_pendente,
        "num_linhas_consumidas": num_linhas,
        "preco_medio_boleta": bol.preco_medio,
        "preco_medio_calculado": preco_calc,
        "valor_zeragem": bol.valor_zeragem,
        "data_zeragem": bol.data_zeragem,
        "status": status,
    }


def consumir_estoque(
    candidatos: pd.DataFrame,
    livro1: pd.DataFrame,
    livro2: pd.DataFrame,
) -> ResultadoEtapa3:
    """Logica pura. Retorna matches, resumo por boleta e LIVRO1 com saldo final."""
    for col, df, nome in [("l1_id", livro1, "LIVRO1"),
                          ("l1_id", candidatos, "candidatos"),
                          ("l2_id", livro2, "LIVRO2"),
                          ("l2_id", candidatos, "candidatos")]:
        if col not in df.columns:
            raise ValueError(f"{nome} precisa da coluna '{col}' (verifique etapa1)")

    estoque: dict = dict(zip(livro1["l1_id"], livro1["quantidade"].astype(float)))
    grupos = _indexar_candidatos(candidatos)

    # FIFO: boletas mais antigas tem prioridade no estoque
    livro2_ordenado = livro2.sort_values(["data", "l2_id"])

    all_matches: list[dict] = []
    all_resumo: list[dict] = []

    iterador = livro2_ordenado.itertuples(index=False)
    if tqdm:
        iterador = tqdm(
            iterador, total=len(livro2_ordenado), desc="    Consumindo",
            unit="op", bar_format="{l_bar}{bar:30}{r_bar}",
        )

    for bol in iterador:
        qtd = bol.quantidade
        if pd.isna(qtd) or qtd <= 0:
            all_resumo.append(_linha_resumo(bol, 0.0, 0, None, Status.QTD_INVALIDA))
            continue

        cands = grupos.get(bol.l2_id, [])
        if not cands:
            all_resumo.append(_linha_resumo(bol, 0.0, 0, None, Status.NAO_ENCONTRADO))
            continue

        matches = _consumir(bol, cands, estoque)
        all_matches.extend(matches)

        consumida = sum(m["qtd_usada"] for m in matches)
        status = _definir_status(qtd, consumida)
        preco = _preco_medio_ponderado(matches)
        all_resumo.append(_linha_resumo(bol, consumida, len(matches), preco, status))

    if tqdm and hasattr(iterador, "close"):
        iterador.close()

    matches_df = pd.DataFrame(all_matches)
    resumo_df = pd.DataFrame(all_resumo).sort_values(["status", "data", "boleta"])

    livro1_final = livro1.copy()
    livro1_final["saldo_disponivel"] = livro1_final["l1_id"].map(estoque)

    return ResultadoEtapa3(matches_df, resumo_df, livro1_final)


def executar(
    candidatos: pd.DataFrame,
    livro1: pd.DataFrame,
    livro2: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    print(f"  Processando {len(livro2):,} operacoes do LIVRO2...")
    resultado = consumir_estoque(candidatos, livro1, livro2)

    caminho = pasta_saida() / "etapa3_matches.xlsx"
    salvar_excel(caminho, {"resumo": resultado.resumo, "matches": resultado.matches})

    _imprimir_stats(resultado)
    print(f"  Salvo em: {caminho}")
    return resultado.matches, resultado.resumo, resultado.livro1_final


def _imprimir_stats(r: ResultadoEtapa3) -> None:
    print(f"\n  Total operacoes processadas: {len(r.resumo):,}")
    for status, count in r.resumo["status"].value_counts().items():
        pct = count / len(r.resumo) * 100
        print(f"    {status:16s}: {count:>6,} ({pct:5.1f}%)")

    consumido = (r.livro1_final["quantidade"] - r.livro1_final["saldo_disponivel"]).sum()
    total = r.livro1_final["quantidade"].sum()
    pct = consumido / total * 100 if total > 0 else 0
    print(f"  Estoque LIVRO1 consumido: {consumido:,.0f} de {total:,.0f} ({pct:.1f}%)")
    residuais = (r.livro1_final["saldo_disponivel"] > EPSILON).sum()
    print(f"  Linhas LIVRO1 com saldo residual: {residuais:,}")
