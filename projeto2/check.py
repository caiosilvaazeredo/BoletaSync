import pandas as pd

xls = pd.ExcelFile("excels/Relatorio_mensal.xlsx")

# Ver todas as colunas de ABEVA124 em Operacoes Compra
df = pd.read_excel(xls, "Operacoes Compra", dtype=str)
row = df[df["ticker"].str.contains("ABEVA124", na=False)]
print("=== ABEVA124 no Excel (Operacoes Compra) ===")
for col in df.columns:
    print(f"  {col}: {row[col].values[0]}")

print()

# Verificar como a qtd esta sendo salva (float vs string)
df2 = pd.read_excel(xls, "Operacoes Compra")
row2 = df2[df2["ticker"].str.contains("ABEVA124", na=False)]
print("=== Tipos de dados (sem dtype=str) ===")
for col in df2.columns:
    val = row2[col].values[0]
    print(f"  {col}: {val!r} (type={type(val).__name__})")

print()

# Ver amostra de qtd pra ver se esta truncando
print("=== Primeiras 5 qtd_liquidacao (como string) ===")
for v in df["qtd_liquidacao"].head(5):
    print(f"  '{v}'")

print()
print("=== Primeiras 5 qtd_liquidacao (sem dtype=str) ===")
for v in df2["qtd_liquidacao"].head(5):
    print(f"  {v!r}")
