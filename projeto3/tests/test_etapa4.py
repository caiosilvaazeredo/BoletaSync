"""Testa as tolerancias e flags de qualidade da etapa 4."""
from __future__ import annotations

import pandas as pd

from etapa4 import validar


def _resumo_match_perfeito() -> pd.DataFrame:
    return pd.DataFrame([{
        "l2_id": 0,
        "boleta": "101",
        "tipo": "Operacao",
        "data": pd.Timestamp("2026-01-05"),
        "ticker": "PETR4",
        "bs": "B",
        "qtd_boleta": 3000,
        "qtd_consumida": 3000,
        "qtd_pendente": 0,
        "num_linhas_consumidas": 3,
        "preco_medio_boleta": 30.00,
        "preco_medio_calculado": 30.00,
        "valor_zeragem": 0.0,
        "data_zeragem": pd.NaT,
        "status": "MATCH",
    }])


def test_match_perfeito_sem_divergencia():
    r = validar(_resumo_match_perfeito(), pd.DataFrame())
    linha = r.iloc[0]
    assert linha["status_tol"] == "MATCH"
    assert linha["qualidade"] == "OK"
    assert linha["diff_qty_pct"] == 0.0


def test_parcial_dentro_tolerancia_vira_match_tol():
    """Boleta pede 3000, consumiu 2985 (-0.5%). Com tol=2% deve virar MATCH_TOL."""
    resumo = _resumo_match_perfeito()
    resumo.loc[0, "qtd_consumida"] = 2985
    resumo.loc[0, "qtd_pendente"] = 15
    resumo.loc[0, "status"] = "PARCIAL"

    r = validar(resumo, pd.DataFrame())
    assert r.iloc[0]["status_tol"] == "MATCH_TOL"


def test_parcial_fora_tolerancia_continua_parcial():
    """Boleta pede 3000, consumiu 2500 (-16.7%). Fora da tol=2%, segue PARCIAL."""
    resumo = _resumo_match_perfeito()
    resumo.loc[0, "qtd_consumida"] = 2500
    resumo.loc[0, "qtd_pendente"] = 500
    resumo.loc[0, "status"] = "PARCIAL"

    r = validar(resumo, pd.DataFrame())
    assert r.iloc[0]["status_tol"] == "PARCIAL"


def test_divergencia_preco_acima_tolerancia():
    resumo = _resumo_match_perfeito()
    resumo.loc[0, "preco_medio_calculado"] = 31.50  # +5%, acima de 2%
    r = validar(resumo, pd.DataFrame())
    assert r.iloc[0]["qualidade"] in ("DIV_PRECO", "DIV_MULTIPLA")


def test_preco_zero_na_boleta_nao_gera_divergencia():
    """Quando preco_medio_boleta=0 a validacao de preco deve ser ignorada."""
    resumo = _resumo_match_perfeito()
    resumo.loc[0, "preco_medio_boleta"] = 0.0
    resumo.loc[0, "preco_medio_calculado"] = 5.0
    r = validar(resumo, pd.DataFrame())
    assert pd.isna(r.iloc[0]["diff_preco_pct"])
    assert r.iloc[0]["qualidade"] == "OK"
