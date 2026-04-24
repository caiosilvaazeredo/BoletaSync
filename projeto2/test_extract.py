"""Teste rapido do extrator - sem multiprocessing."""
import sys
import os
sys.stdout.reconfigure(line_buffering=True)
os.chdir(r'c:\Users\lfalm\OneDrive\Documentos\marquinhos\projeto2')

print("1. Importando libs...")
from pathlib import Path
import re
import unicodedata
import pdfplumber
from pypdf import PdfReader
print("   OK")

# Limpa partes antigas
pdf_dir = Path("pdf")
for f in pdf_dir.glob("*_parte*.pdf"):
    f.unlink()

def norm(t):
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c))
    return t.upper()

def limpar(v):
    if v is None:
        return ""
    return str(v).replace("\n", "").strip()

def detectar_secao(texto):
    primeiras = "\n".join(texto.splitlines()[:12])
    n = norm(primeiras)
    if "POSICAO DE OPCOES COMPRADAS" in n:
        return "Posicao Compradas"
    if "POSICAO DE OPCOES VENDIDAS" in n:
        return "Posicao Vendidas"
    if "OPCOES DE COMPRA" in n and "OPERACOES" in n:
        return "Operacoes Compra"
    if "OPCOES DE VENDA" in n and "OPERACOES" in n:
        return "Operacoes Venda"
    return None

REGEX_OP = re.compile(
    r"^(?P<corretora>[A-Z]{3,})\s+"
    r"(?P<ticker>[A-Z0-9]+)\s+"
    r"(?P<ativo>.+?)\s+"
    r"(?P<data_liq>\d{2}/\d{2}/\d{4})\s+"
    r"(?P<cv_liq>[CV])\s+"
    r"(?P<qtd_liq>[\d.]+)\s+"
    r"R\$\s*(?P<preco_liq>[\d.,]+)\s+"
    r"(?:-?\s*R\$\s*(?P<total_liq>[\d.,]+))\s+"
    r"(?P<data_est>\d{2}/\d{2}/\d{4})\s+"
    r"(?P<cv_est>[CV])\s+"
    r"(?P<qtd_est>[\d.]+)\s+"
    r"R\$\s*(?P<preco_est>[\d.,]+)\s+"
    r"(?:-?\s*R\$\s*(?P<total_est>[\d.,]+))\s+"
    r"(?P<res_comum>-?R\$\s*[\d.,]+|-)\s+"
    r"(?P<res_daytrade>-?R\$\s*[\d.,]+|-)$"
)

print("2. Abrindo PDF...")
pdf_path = pdf_dir / "Relatorio_mensal.pdf"
contagem = {"Posicao Compradas": 0, "Posicao Vendidas": 0, "Operacoes Compra": 0, "Operacoes Venda": 0, "Sem secao": 0}
registros_posicao = []
registros_operacoes = []

with pdfplumber.open(pdf_path) as pdf:
    total = len(pdf.pages)
    print(f"   {total} paginas")

    for idx, page in enumerate(pdf.pages, 1):
        if idx % 10 == 0:
            print(f"   pagina {idx}/{total}...")

        texto = page.extract_text() or ""
        if not texto.strip():
            continue

        secao = detectar_secao(texto)
        if not secao:
            contagem["Sem secao"] += 1
            continue

        contagem[secao] += 1

        if secao in ("Posicao Compradas", "Posicao Vendidas"):
            tables = page.extract_tables()
            for table in tables:
                for row in table:
                    if not row or len(row) < 12:
                        continue
                    c0 = limpar(row[0])
                    c0n = norm(c0)
                    if not c0 or c0n in ("", "CORRETORA"):
                        continue
                    if "POSICAO" in c0n or "OPCOES" in c0n or "DISCLAIMER" in c0n:
                        continue
                    if not re.match(r"^[A-Z]{3,}$", c0n):
                        continue
                    registros_posicao.append({
                        "pagina": idx,
                        "secao": secao,
                        "corretora": c0,
                        "ticker": limpar(row[1]),
                        "ativo": limpar(row[2]),
                    })
        else:
            linhas = texto.splitlines()
            i = 0
            while i < len(linhas):
                linha = re.sub(r"\s+", " ", linhas[i]).strip()
                i += 1
                if not linha:
                    continue
                if norm(linha).startswith("DISCLAIMER"):
                    break
                m = REGEX_OP.match(linha)
                if not m:
                    continue
                ticker = m.group("ticker")
                while i < len(linhas):
                    prox = linhas[i].strip()
                    if not prox:
                        i += 1
                        continue
                    if re.match(r"^[A-Z0-9]{1,4}$", prox) and not re.match(r"^\d{2}/", prox):
                        ticker = ticker + prox
                        i += 1
                    else:
                        break
                registros_operacoes.append({
                    "pagina": idx,
                    "secao": secao,
                    "corretora": m.group("corretora"),
                    "ticker": ticker,
                })

print("\n3. Resultados:")
print(f"   Paginas por secao: {contagem}")
print(f"   Registros Posicao: {len(registros_posicao)}")
print(f"   Registros Operacoes: {len(registros_operacoes)}")
print(f"   Total: {len(registros_posicao) + len(registros_operacoes)}")

if registros_posicao:
    print(f"\n   Exemplo Posicao: {registros_posicao[0]}")
if registros_operacoes:
    print(f"   Exemplo Operacoes: {registros_operacoes[0]}")

print("\n4. Gerando Excel...")
import pandas as pd

Path("excels").mkdir(exist_ok=True)
with pd.ExcelWriter("excels/Relatorio_mensal.xlsx", engine="openpyxl") as writer:
    if registros_posicao:
        pd.DataFrame(registros_posicao).to_excel(writer, sheet_name="Posicao", index=False)
    if registros_operacoes:
        pd.DataFrame(registros_operacoes).to_excel(writer, sheet_name="Operacoes", index=False)

print("   DONE!")
