"""Testa o consumo de estoque com o exemplo PETR4 do documento.

Cenario do doc:
  LIVRO1: 4 linhas PETR4 (A=1000@30, B=1000@30.05, C=1000@29.95, D=500@30.10)
  LIVRO2: boleta #101 PETR4 3000@30
  Esperado:
    - A, B, C consumidas integralmente
    - D intocada (500 de saldo)
    - status = MATCH
"""
from __future__ import annotations

import pandas as pd
import pytest

from etapa2 import filtrar
from etapa3 import consumir_estoque


def _livro1_petr4() -> pd.DataFrame:
    return pd.DataFrame({
        "arquivo_pdf": ["nota.pdf"] * 4,
        "nr_nota": [100, 100, 100, 100],
        "pagina": [1, 1, 1, 1],
        "folha": [1, 1, 1, 1],
        "data_pregao": pd.to_datetime(["2026-01-05"] * 4),
        "cv": ["C", "C", "C", "C"],
        "codigo": ["PETR4"] * 4,
        "tipo_mercado": ["VISTA"] * 4,
        "quantidade": [1000, 1000, 1000, 500],
        "preco_ajuste": [30.00, 30.05, 29.95, 30.10],
        "valor_operacao_ajuste": [30000.0, 30050.0, 29950.0, 15050.0],
        "saldo_disponivel": [1000, 1000, 1000, 500],
        "l1_id": [0, 1, 2, 3],
    })


def _livro2_petr4(qtd: int = 3000, preco: float = 30.00) -> pd.DataFrame:
    return pd.DataFrame({
        "boleta": ["101"],
        "tipo": ["Operacao"],
        "data": pd.to_datetime(["2026-01-05"]),
        "bs": ["B"],
        "ticker": ["PETR4"],
        "quantidade": [qtd],
        "preco_medio": [preco],
        "valor_zeragem": [0.0],
        "data_zeragem": pd.to_datetime([pd.NaT]),
        "l2_id": [0],
    })


def test_exemplo_petr4_do_documento():
    livro1 = _livro1_petr4()
    livro2 = _livro2_petr4()
    candidatos, _sem = filtrar(livro1, livro2)
    r = consumir_estoque(candidatos, livro1, livro2)

    # 3 linhas consumidas (A, B, C)
    assert len(r.matches) == 3
    ids_usados = set(r.matches["l1_id"])
    assert ids_usados == {0, 1, 2}

    # D (id=3) intacta com saldo 500
    saldo_final = dict(zip(r.livro1_final["l1_id"], r.livro1_final["saldo_disponivel"]))
    assert saldo_final[3] == 500
    assert saldo_final[0] == 0
    assert saldo_final[1] == 0
    assert saldo_final[2] == 0

    # Status = MATCH, qtd_consumida = 3000
    assert len(r.resumo) == 1
    linha = r.resumo.iloc[0]
    assert linha["status"] == "MATCH"
    assert linha["qtd_consumida"] == 3000

    # Preco medio ponderado = (30.00 + 30.05 + 29.95) / 3 = 30.00
    assert linha["preco_medio_calculado"] == pytest.approx(30.00)


def test_consumo_parcial_gera_status_parcial():
    livro1 = _livro1_petr4()
    # Boleta pede 5000 mas so ha 3500 disponiveis (1000+1000+1000+500)
    livro2 = _livro2_petr4(qtd=5000)
    candidatos, _ = filtrar(livro1, livro2)
    r = consumir_estoque(candidatos, livro1, livro2)

    linha = r.resumo.iloc[0]
    assert linha["status"] == "PARCIAL"
    assert linha["qtd_consumida"] == 3500
    assert linha["qtd_pendente"] == 1500


def test_boleta_sem_candidatos_gera_nao_encontrado():
    livro1 = _livro1_petr4()
    # Ticker diferente -> nao deve haver candidatos
    livro2 = _livro2_petr4()
    livro2["ticker"] = ["VALE3"]

    candidatos, sem = filtrar(livro1, livro2)
    assert len(candidatos) == 0
    assert len(sem) == 1

    r = consumir_estoque(candidatos, livro1, livro2)
    linha = r.resumo.iloc[0]
    assert linha["status"] == "NAO_ENCONTRADO"
    assert linha["qtd_consumida"] == 0


def test_buy_nao_consome_linha_de_venda():
    """Boleta de compra (B) nao deve casar com linhas de venda (V) do LIVRO1."""
    livro1 = _livro1_petr4()
    livro1["cv"] = ["V", "V", "V", "V"]  # tudo venda
    livro2 = _livro2_petr4()  # boleta de compra (B)

    candidatos, sem = filtrar(livro1, livro2)
    assert len(candidatos) == 0
    assert len(sem) == 1


def test_duas_boletas_compartilham_estoque_em_fifo():
    """Duas boletas do mesmo ticker consomem estoque na ordem da data."""
    livro1 = _livro1_petr4()

    # Ambas na mesma data; FIFO desempata por l2_id (201 antes de 202)
    livro2 = pd.DataFrame({
        "boleta": ["201", "202"],
        "tipo": ["Operacao", "Operacao"],
        "data": pd.to_datetime(["2026-01-05", "2026-01-05"]),
        "bs": ["B", "B"],
        "ticker": ["PETR4", "PETR4"],
        "quantidade": [2500, 500],
        "preco_medio": [30.00, 30.10],
        "valor_zeragem": [0.0, 0.0],
        "data_zeragem": pd.to_datetime([pd.NaT, pd.NaT]),
        "l2_id": [0, 1],
    })

    candidatos, _ = filtrar(livro1, livro2)
    r = consumir_estoque(candidatos, livro1, livro2)

    # Boleta 201 (primeira no FIFO) consome 2500: A (1000) + B (1000) + 500 de C
    # Boleta 202 consome 500 da C (saldo) e completa -- total consumida 500
    resumo_201 = r.resumo[r.resumo["boleta"] == "201"].iloc[0]
    resumo_202 = r.resumo[r.resumo["boleta"] == "202"].iloc[0]

    assert resumo_201["status"] == "MATCH"
    assert resumo_201["qtd_consumida"] == 2500
    assert resumo_202["status"] == "MATCH"
    assert resumo_202["qtd_consumida"] == 500

    # Saldo final: A=0, B=0, C=0, D=500
    saldo = dict(zip(r.livro1_final["l1_id"], r.livro1_final["saldo_disponivel"]))
    assert saldo[0] == 0
    assert saldo[1] == 0
    assert saldo[2] == 0
    assert saldo[3] == 500
