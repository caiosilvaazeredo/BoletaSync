"""
main.py - Extrator de Operacoes de Opcoes (PDF -> Excel)

Este programa le arquivos PDF de "Relatorio Mensal" de corretoras de valores
e extrai as tabelas de operacoes de opcoes (compra e venda), gerando um
arquivo Excel (.xlsx) com os dados organizados.

O PDF contem varias secoes. Este programa foca em duas:
  - "Opcoes de Compra - Operacoes": operacoes realizadas com opcoes de compra (CALL)
  - "Opcoes de Venda - Operacoes": operacoes realizadas com opcoes de venda (PUT)

Cada secao vira uma aba separada no Excel gerado.

Como funciona:
  1. Procura todos os arquivos .pdf na pasta "pdf/"
  2. Para cada PDF, percorre todas as paginas
  3. Em cada pagina, verifica no cabecalho se e uma secao de interesse
  4. Se for, extrai os dados da tabela usando regex (expressao regular)
  5. Para quando encontra "Disclaimer" (fim da tabela)
  6. Salva tudo num arquivo Excel na pasta "excels/"
"""

# ============================================================
# IMPORTACOES
# ============================================================

# re: biblioteca para expressoes regulares (usada para extrair dados das linhas do PDF)
import re

# sys: acesso a funcoes do sistema (usada para configurar a saida do terminal)
import sys

# time: medicao de tempo (usada para mostrar quanto tempo levou o processamento)
import time

# unicodedata: manipulacao de caracteres Unicode (usada para remover acentos na comparacao)
import unicodedata

# Path: forma moderna de trabalhar com caminhos de arquivos e pastas
from pathlib import Path

# pandas: biblioteca para manipulacao de dados tabulares (usada para criar o Excel)
import pandas as pd

# pdfplumber: biblioteca para extrair texto de arquivos PDF
import pdfplumber

# tqdm: biblioteca que mostra uma barra de progresso no terminal
from tqdm import tqdm

# Configura o terminal para mostrar as mensagens imediatamente (sem esperar buffer encher)
sys.stdout.reconfigure(line_buffering=True)


# ============================================================
# CONFIGURACOES
# ============================================================

# Pasta onde o usuario deve colocar os PDFs de entrada
PASTA_PDFS = Path("pdf")

# Pasta onde os Excels gerados serao salvos (criada automaticamente)
PASTA_EXCELS = Path("excels")

# Nomes das secoes (usados como nome das abas no Excel)
SECAO_OP_COMPRA = "Opcoes de Compra"
SECAO_OP_VENDA = "Opcoes de Venda"

# Colunas que o Excel tera (na ordem)
# Cada linha extraida do PDF vira uma linha no Excel com essas colunas
COLUNAS_OPERACOES = [
    "arquivo",            # nome do PDF de onde veio o dado
    "pagina",             # numero da pagina no PDF
    "secao",              # "Opcoes de Compra" ou "Opcoes de Venda"
    "corretora",          # nome da corretora (ex: TERRA, ATIVA, RICO)
    "ticker",             # codigo do ativo (ex: ABEVA124, BBASA220W2)
    "ativo",              # nome completo (ex: ABEVA124 ON)
    "data_liquidacao",    # data da liquidacao (dd/mm/aaaa)
    "cv_liquidacao",      # C = Compra, V = Venda (na liquidacao)
    "qtd_liquidacao",     # quantidade negociada na liquidacao
    "preco_liquidacao",   # preco unitario na liquidacao
    "total_liquidacao",   # valor total da liquidacao (qtd x preco)
    "data_estoque",       # data da operacao no estoque
    "cv_estoque",         # C = Compra, V = Venda (no estoque)
    "qtd_estoque",        # quantidade no estoque
    "preco_estoque",      # preco unitario no estoque
    "total_estoque",      # valor total no estoque
    "resultado_comum",    # resultado da operacao comum (lucro/prejuizo)
    "resultado_daytrade", # resultado de daytrade (lucro/prejuizo ou "-")
]

# ============================================================
# REGEX PRINCIPAL
# ============================================================
# Esta expressao regular (regex) identifica cada linha de dados da tabela.
# Cada "grupo nomeado" (?P<nome>...) captura um campo especifico.
#
# Exemplo de linha no PDF:
#   TERRA ABEVA124 ABEVA124 ON 01/12/2025 C 65.000 R$ 1,67 R$ 108.716,89 26/11/2025 V 65.000 R$ 1,48 R$ 95.957,16 -R$ 12.759,73 -
#
# A regex quebra essa linha nos campos: corretora, ticker, ativo, datas, C/V, quantidades, precos, totais e resultados.

_REGEX_OPERACOES = re.compile(
    r"^(?P<corretora>[A-Z]{3,})\s+"          # Corretora: 3+ letras maiusculas (ex: TERRA)
    r"(?P<ticker>[A-Z0-9]+)\s+"              # Ticker: letras e numeros (ex: ABEVA124)
    r"(?P<ativo>.+?)\s+"                     # Ativo: nome completo (ex: ABEVA124 ON)
    r"(?P<data_liq>\d{2}/\d{2}/\d{4})\s+"    # Data liquidacao (dd/mm/aaaa)
    r"(?P<cv_liq>[CV])\s+"                   # C ou V (Compra/Venda na liquidacao)
    r"(?P<qtd_liq>[\d.]+)\s+"                # Quantidade (ex: 65.000)
    r"R\$\s*(?P<preco_liq>[\d.,]+)\s+"       # Preco com R$ (ex: R$ 1,67)
    r"(?:-?\s*R\$\s*(?P<total_liq>[\d.,]+))\s+"  # Total com R$ (ex: R$ 108.716,89)
    r"(?P<data_est>\d{2}/\d{2}/\d{4})\s+"    # Data estoque (dd/mm/aaaa)
    r"(?P<cv_est>[CV])\s+"                   # C ou V (Compra/Venda no estoque)
    r"(?P<qtd_est>[\d.]+)\s+"                # Quantidade estoque
    r"R\$\s*(?P<preco_est>[\d.,]+)\s+"       # Preco estoque com R$
    r"(?:-?\s*R\$\s*(?P<total_est>[\d.,]+))\s+"  # Total estoque com R$
    r"(?P<res_comum>-?R\$\s*[\d.,]+|-)\s+"   # Resultado comum (valor ou "-")
    r"(?P<res_daytrade>-?R\$\s*[\d.,]+|-)$"  # Resultado daytrade (valor ou "-")
)


# ============================================================
# FUNCOES AUXILIARES
# ============================================================

def _norm(texto: str) -> str:
    """Remove acentos e converte para maiusculas.

    Isso e necessario porque o texto extraido do PDF pode ter acentos
    em formatos diferentes (ex: "Opções" vs "Opcoes"). Normalizando,
    a comparacao funciona independente de acentuacao.

    Exemplo: "Opções de Compra" -> "OPCOES DE COMPRA"
    """
    texto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in texto if not unicodedata.combining(c)).upper()


def _detectar_secao(texto: str) -> str | None:
    """Verifica se a pagina e uma secao de interesse (Opcoes de Compra ou Venda).

    Le as 12 primeiras linhas da pagina (cabecalho) e procura pelas palavras-chave.
    Retorna o nome da secao se encontrar, ou None se a pagina nao for relevante.
    """
    # Pega so as primeiras 12 linhas (o cabecalho da pagina)
    cabecalho = _norm("\n".join(texto.splitlines()[:12]))

    # Verifica se contem as palavras-chave de cada secao
    if "OPCOES DE COMPRA" in cabecalho and "OPERACOES" in cabecalho:
        return SECAO_OP_COMPRA
    if "OPCOES DE VENDA" in cabecalho and "OPERACOES" in cabecalho:
        return SECAO_OP_VENDA

    # Pagina nao e das secoes que nos interessam
    return None


# ============================================================
# EXTRACAO DE DADOS
# ============================================================

def _extrair_operacoes(texto: str, secao: str, arquivo: str, pagina: int) -> list[dict]:
    """Extrai as linhas de dados de uma pagina de operacoes.

    Percorre cada linha do texto da pagina e tenta fazer match com a regex.
    Se a linha casar com o padrao, extrai todos os campos e monta um dicionario.

    Trata tambem tickers "quebrados": quando o PDF quebra um ticker longo
    em duas linhas (ex: "ABEVA125" na linha 1 e "W1" na linha 2),
    o codigo junta as partes automaticamente -> "ABEVA125W1".

    Para de processar quando encontra "DISCLAIMER" (marcacao de fim da tabela).
    """
    registros = []       # Lista que vai guardar os dados extraidos
    linhas = texto.splitlines()  # Quebra o texto da pagina em linhas
    i = 0                # Indice da linha atual

    while i < len(linhas):
        # Normaliza espacos multiplos em um so (o PDF as vezes tem espacos extras)
        linha = re.sub(r"\s+", " ", linhas[i]).strip()
        i += 1

        # Pula linhas vazias
        if not linha:
            continue

        # Se chegar no "Disclaimer", acabou a tabela nesta pagina
        if _norm(linha).startswith("DISCLAIMER"):
            break

        # Tenta casar a linha com o padrao da regex
        m = _REGEX_OPERACOES.match(linha)
        if not m:
            # Linha nao e de dados (pode ser cabecalho, subtitulo, etc.)
            continue

        # Extrai o ticker. Pode estar incompleto se o PDF quebrou em 2 linhas
        ticker = m.group("ticker")

        # Verifica se a proxima linha e uma continuacao do ticker
        # (fragmentos curtos como "W1", "4", "W5" que sao o resto do ticker)
        while i < len(linhas):
            prox = linhas[i].strip()
            if not prox:
                i += 1
                continue
            # Se for um fragmento curto (1-4 caracteres, letras/numeros)
            # e NAO for uma data (dd/...), e parte do ticker
            if re.match(r"^[A-Z0-9]{1,4}$", prox) and not re.match(r"^\d{2}/", prox):
                ticker += prox  # Junta ao ticker
                i += 1
            else:
                break

        # Monta o dicionario com todos os campos extraidos
        registros.append({
            "arquivo": arquivo,
            "pagina": pagina,
            "secao": secao,
            "corretora": m.group("corretora"),
            "ticker": ticker,
            "ativo": m.group("ativo").strip(),
            "data_liquidacao": m.group("data_liq"),
            "cv_liquidacao": m.group("cv_liq"),
            "qtd_liquidacao": m.group("qtd_liq"),
            "preco_liquidacao": "R$ " + m.group("preco_liq"),
            "total_liquidacao": "R$ " + m.group("total_liq"),
            "data_estoque": m.group("data_est"),
            "cv_estoque": m.group("cv_est"),
            "qtd_estoque": m.group("qtd_est"),
            "preco_estoque": "R$ " + m.group("preco_est"),
            "total_estoque": "R$ " + m.group("total_est"),
            "resultado_comum": m.group("res_comum").strip(),
            "resultado_daytrade": m.group("res_daytrade").strip(),
        })

    return registros


# ============================================================
# PROCESSAMENTO DE UM PDF
# ============================================================

def processar_pdf(caminho: Path) -> dict[str, list[dict]]:
    """Processa um PDF inteiro e retorna os dados extraidos.

    Abre o PDF, percorre cada pagina com barra de progresso,
    detecta se a pagina e de interesse e extrai os dados.

    Retorna um dicionario onde:
      - chave = nome da secao ("Opcoes de Compra" ou "Opcoes de Venda")
      - valor = lista de dicionarios (cada um e uma linha da tabela)
    """
    dados: dict[str, list[dict]] = {}
    arquivo = caminho.name  # Ex: "Relatorio_mensal.pdf"

    # Abre o PDF e percorre pagina por pagina com barra de progresso
    with pdfplumber.open(caminho) as pdf:
        barra = tqdm(
            pdf.pages,
            desc=f"  {arquivo}",
            unit="pag",
            bar_format="  {desc}: {percentage:3.0f}%|{bar:25}| {n_fmt}/{total_fmt} [{elapsed}<{remaining}]",
        )
        for idx, page in enumerate(barra, 1):
            # Extrai o texto da pagina (pode ser vazio em paginas so com imagens)
            texto = page.extract_text() or ""
            if not texto.strip():
                continue

            # Verifica se e uma pagina de Opcoes de Compra ou Venda
            secao = _detectar_secao(texto)
            if not secao:
                continue  # Pagina nao e relevante, pula

            # Extrai os dados da tabela nesta pagina
            regs = _extrair_operacoes(texto, secao, arquivo, idx)
            if regs:
                # Adiciona os registros na lista da secao correspondente
                dados.setdefault(secao, []).extend(regs)

    return dados


# ============================================================
# GERACAO DO EXCEL
# ============================================================

def salvar_excel(nome_base: str, dados: dict[str, list[dict]]) -> str:
    """Salva os dados extraidos em um arquivo Excel (.xlsx).

    Cria uma aba para cada secao (Opcoes de Compra e Opcoes de Venda).
    Todos os valores sao salvos como texto para preservar a formatacao
    original do PDF (ex: "65.000" nao vira 65.0).

    Retorna o nome do arquivo gerado.
    """
    caminho = PASTA_EXCELS / f"{nome_base}.xlsx"

    # Cria o arquivo Excel com uma aba por secao
    with pd.ExcelWriter(caminho, engine="openpyxl") as writer:
        for secao, registros in dados.items():
            # Cria um DataFrame (tabela) com os registros
            # dtype=str garante que tudo e salvo como texto
            df = pd.DataFrame(registros, dtype=str).reindex(columns=COLUNAS_OPERACOES)

            # Salva na aba com o nome da secao (max 31 caracteres, limite do Excel)
            df.to_excel(writer, sheet_name=secao[:31], index=False)

    return caminho.name


# ============================================================
# FUNCAO PRINCIPAL
# ============================================================

def main() -> None:
    """Funcao principal do programa.

    1. Procura PDFs na pasta "pdf/"
    2. Processa cada um extraindo dados de operacoes
    3. Gera Excel na pasta "excels/"
    4. Mostra resumo no terminal
    """
    # Marca o tempo de inicio para calcular a duracao total
    t0 = time.perf_counter()

    # Verifica se a pasta de PDFs existe
    if not PASTA_PDFS.exists():
        print(f"Pasta '{PASTA_PDFS}' nao existe. Crie a pasta e coloque os PDFs dentro.")
        return

    # Lista todos os PDFs na pasta, em ordem alfabetica
    pdfs = sorted(PASTA_PDFS.glob("*.pdf"))
    if not pdfs:
        print("Nenhum PDF encontrado na pasta 'pdf/'.")
        return

    # Cria a pasta de saida se nao existir
    PASTA_EXCELS.mkdir(parents=True, exist_ok=True)
    print()

    total_registros = 0
    excels_gerados = []

    # Processa cada PDF encontrado
    for pdf_path in pdfs:
        dados = processar_pdf(pdf_path)

        # Se nao encontrou dados relevantes neste PDF
        if not dados:
            print(f"  {pdf_path.name}: nenhum dado encontrado")
            continue

        # Gera o Excel com os dados extraidos
        nome_base = pdf_path.stem  # Nome sem extensao (ex: "Relatorio_mensal")
        excel = salvar_excel(nome_base, dados)
        excels_gerados.append(excel)

        # Mostra quantos registros foram extraidos de cada secao
        for secao, regs in dados.items():
            total_registros += len(regs)
            print(f"    {secao}: {len(regs)} registros")

    # Calcula o tempo total
    dt = time.perf_counter() - t0
    m, s = divmod(int(dt), 60)
    tempo = f"{m}min {s}s" if m else f"{s}s"

    # Mostra o resumo final
    print(f"\n  {len(pdfs)} PDF(s) processado(s) -> {total_registros} registros")
    for ex in excels_gerados:
        print(f"  Excel: excels/{ex}")
    print(f"  Tempo: {tempo}\n")


# Ponto de entrada: so executa se rodar "python main.py" diretamente
if __name__ == "__main__":
    main()
