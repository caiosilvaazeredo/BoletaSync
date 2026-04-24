from pathlib import Path

import pandas as pd

try:
    from tqdm import tqdm
except ImportError:
    tqdm = None

PASTA_SAIDA = Path("saida")

# Tolerancia para comparacoes de float (evita "dust" de subtracoes decimais)
EPSILON = 1e-9

STATUS_MATCH = "MATCH"
STATUS_PARCIAL = "PARCIAL"
STATUS_NAO_ENCONTRADO = "NAO_ENCONTRADO"
STATUS_QTD_INVALIDA = "QTD_INVALIDA"


def _indexar_candidatos(candidatos: pd.DataFrame) -> dict:
    """Agrupa candidatos por l2_id em ordem de consumo: data_pregao asc, l1_id asc."""
    ordenados = candidatos.sort_values(["data_pregao", "l1_id"])
    grupos: dict = {}
    for row in ordenados.itertuples(index=False):
        grupos.setdefault(row.l2_id, []).append(row)
    return grupos


def _preco_medio_ponderado(matches: list) -> float | None:
    """Preco medio das linhas consumidas, ponderado pela qtd_usada."""
    validos = [(m["qtd_usada"], m["preco_ajuste"])
               for m in matches if pd.notna(m["preco_ajuste"])]
    if not validos:
        return None
    soma_qv = sum(q * p for q, p in validos)
    soma_q = sum(q for q, _ in validos)
    return soma_qv / soma_q if soma_q > 0 else None


def _linha_resumo(bol, qtd_consumida: float, num_linhas: int,
                  preco_calc: float | None, status: str) -> dict:
    qtd_boleta = bol.quantidade
    qtd_pendente = None
    if pd.notna(qtd_boleta):
        qtd_pendente = max(0.0, float(qtd_boleta) - qtd_consumida)
    return {
        "l2_id": bol.l2_id,
        "boleta": bol.boleta,
        "tipo": bol.tipo,
        "data": bol.data,
        "ticker": bol.ticker,
        "bs": bol.bs,
        "qtd_boleta": qtd_boleta,
        "qtd_consumida": qtd_consumida,
        "qtd_pendente": qtd_pendente,
        "num_linhas_consumidas": num_linhas,
        "preco_medio_boleta": bol.preco_medio,
        "preco_medio_calculado": preco_calc,
        "valor_zeragem": bol.valor_zeragem,
        "data_zeragem": bol.data_zeragem,
        "status": status,
    }


def _consumir(bol, cands: list, estoque: dict) -> list:
    """Consome saldo das linhas candidatas ate cobrir a qtd da boleta."""
    qtd_pendente = float(bol.quantidade)
    matches: list = []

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
            "ticker": bol.ticker,
            "bs": bol.bs,
            "qtd_boleta": bol.quantidade,
            "preco_medio_boleta": bol.preco_medio,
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


def _definir_status(qtd_boleta: float, qtd_consumida: float) -> str:
    qtd_pendente = float(qtd_boleta) - qtd_consumida
    if qtd_consumida <= EPSILON:
        return STATUS_NAO_ENCONTRADO
    if qtd_pendente <= EPSILON:
        return STATUS_MATCH
    return STATUS_PARCIAL


def executar(
    candidatos: pd.DataFrame,
    livro1: pd.DataFrame,
    livro2: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Etapa 3: consumo sequencial do estoque do LIVRO1 para cada operacao do LIVRO2.

    Retorna (matches_df, resumo_df, livro1_final).
    """
    for col, df, nome in [("l1_id", livro1, "LIVRO1"),
                          ("l1_id", candidatos, "candidatos"),
                          ("l2_id", livro2, "LIVRO2"),
                          ("l2_id", candidatos, "candidatos")]:
        if col not in df.columns:
            raise ValueError(f"{nome} precisa da coluna '{col}' (verifique etapa1)")

    print("  Inicializando estoque do LIVRO1...")
    estoque: dict = dict(zip(livro1["l1_id"], livro1["quantidade"].astype(float)))

    print("  Indexando candidatos por l2_id...")
    grupos = _indexar_candidatos(candidatos)

    # LIVRO2 ordenado por (data, l2_id): boletas mais antigas tem prioridade no estoque
    livro2_ordenado = livro2.sort_values(["data", "l2_id"])

    print(f"  Processando {len(livro2_ordenado):,} operacoes do LIVRO2...")

    all_matches: list = []
    all_resumo: list = []

    if tqdm:
        iterador = tqdm(
            livro2_ordenado.itertuples(index=False),
            total=len(livro2_ordenado),
            desc="    Consumindo",
            unit="op",
            bar_format="{l_bar}{bar:30}{r_bar}",
        )
    else:
        iterador = livro2_ordenado.itertuples(index=False)

    for bol in iterador:
        qtd_boleta = bol.quantidade

        if pd.isna(qtd_boleta) or qtd_boleta <= 0:
            all_resumo.append(_linha_resumo(bol, 0.0, 0, None, STATUS_QTD_INVALIDA))
            continue

        cands = grupos.get(bol.l2_id, [])

        if not cands:
            all_resumo.append(_linha_resumo(bol, 0.0, 0, None, STATUS_NAO_ENCONTRADO))
            continue

        matches = _consumir(bol, cands, estoque)
        all_matches.extend(matches)

        qtd_consumida = sum(m["qtd_usada"] for m in matches)
        status = _definir_status(qtd_boleta, qtd_consumida)
        preco_calc = _preco_medio_ponderado(matches)

        all_resumo.append(_linha_resumo(bol, qtd_consumida, len(matches), preco_calc, status))

    if tqdm and hasattr(iterador, "close"):
        iterador.close()

    print("  Montando DataFrames finais...")
    matches_df = pd.DataFrame(all_matches)
    resumo_df = pd.DataFrame(all_resumo).sort_values(["status", "data", "boleta"])

    livro1_final = livro1.copy()
    livro1_final["saldo_disponivel"] = livro1_final["l1_id"].map(estoque)

    print("  Salvando Excel...")
    PASTA_SAIDA.mkdir(parents=True, exist_ok=True)
    caminho = PASTA_SAIDA / "etapa3_matches.xlsx"
    with pd.ExcelWriter(caminho, engine="openpyxl") as writer:
        resumo_df.to_excel(writer, sheet_name="resumo", index=False)
        if not matches_df.empty:
            matches_df.to_excel(writer, sheet_name="matches", index=False)

    print()
    print(f"  Total operacoes processadas: {len(resumo_df):,}")
    for status, count in resumo_df["status"].value_counts().items():
        pct = count / len(resumo_df) * 100
        print(f"    {status:16s}: {count:>6,} ({pct:5.1f}%)")

    consumido = (livro1_final["quantidade"] - livro1_final["saldo_disponivel"]).sum()
    total_l1 = livro1_final["quantidade"].sum()
    pct = consumido / total_l1 * 100 if total_l1 > 0 else 0
    print(f"  Estoque LIVRO1 consumido: {consumido:,.0f} de {total_l1:,.0f} ({pct:.1f}%)")
    linhas_residuo = (livro1_final["saldo_disponivel"] > EPSILON).sum()
    print(f"  Linhas LIVRO1 com saldo residual: {linhas_residuo:,}")
    print(f"  Salvo em: {caminho}")

    return matches_df, resumo_df, livro1_final
