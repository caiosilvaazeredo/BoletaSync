"""
main.py - Programa principal para extrair dados de notas de corretagem em PDF.

O que este programa faz, passo a passo:
  1. Olha a pasta 'pdfs/' e verifica quantas paginas cada PDF tem.
     Se algum PDF for muito grande (mais de 50 paginas), ele e dividido
     em pedacos menores para nao travar o programa.
  2. Para cada PDF, le a primeira pagina e descobre qual corretora
     emitiu a nota (Ativa, Terra ou Rico).
  3. Usa o processador correto da corretora para extrair todas as
     linhas de negociacao (compra/venda de acoes, opcoes, etc).
  4. Salva os dados extraidos em arquivos Excel na pasta 'excels/'.
  5. Processa varios PDFs ao mesmo tempo (em paralelo) para ser mais rapido.
"""

from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed
import os
import sys
import time

import pandas as pd
import pdfplumber
import unicodedata
from pypdf import PdfReader, PdfWriter

try:
    from tqdm import tqdm
except ImportError:
    tqdm = None

from ativa import processar_pdf_ativa
from terra import processar_pdf_terra
from rico import processar_pdf_rico


# ============================================================
# CONFIGURACOES GERAIS
# (ajuste esses valores conforme a necessidade)
# ============================================================

# Pasta onde ficam os PDFs de entrada
PASTA_PDFS = Path("pdfs")

# Pasta onde serao salvos os arquivos Excel gerados
PASTA_EXCELS = Path("excels")

# Maximo de linhas por arquivo Excel
# Se passar desse limite, o Excel e dividido em partes (_parte01, _parte02...)
MAX_LINHAS_POR_EXCEL = 500_000

# Maximo de paginas que um PDF pode ter antes de ser dividido
# PDFs maiores que isso sao cortados em pedacos para nao travar
MAX_PAGINAS_PDF = 50

# Quantos PDFs sao processados ao mesmo tempo (em paralelo)
# Limitado a 2 para nao sobrecarregar o PC (pdfplumber consome muita memoria por processo).
MAX_WORKERS = 2

# Mapa de corretoras -> funcao que sabe ler aquele tipo de nota
PROCESSADORES = {
    "ATIVA": processar_pdf_ativa,
    "TERRA": processar_pdf_terra,
    "RICO": processar_pdf_rico,
}

# Colunas que aparecerao no Excel de saida, na ordem desejada
COLUNAS_EXCEL = [
    "arquivo_pdf",       # Nome do arquivo PDF de origem
    "pagina",            # Numero da pagina dentro do PDF
    "nr_nota",           # Numero da nota de corretagem
    "folha",             # Numero da folha dentro da nota
    "data_pregao",       # Data em que o pregao aconteceu
    "negociacao",        # Tipo de negociacao (ex: 1-BOVESPA)
    "cv",                # C = Compra, V = Venda
    "tipo_mercado",      # Ex: VISTA, OPCAO DE COMPRA, OPCAO DE VENDA
    "prazo",             # Prazo da operacao (ex: 01/26)
    "codigo",            # Codigo do ativo (ex: BBDCA200W2)
    "tipo_titulo",       # Tipo do titulo (ON, PN, CI, etc)
    "strike",            # Preco de exercicio da opcao
    "ativo",             # Nome resumido do ativo (ex: BBDCE)
    "quantidade",        # Quantidade negociada
    "preco_ajuste",      # Preco unitario da operacao
    "valor_operacao_ajuste",  # Valor total da operacao
    "dc",                # D = Debito, C = Credito
]


# ============================================================
# FUNCOES AUXILIARES
# ============================================================

def normalizar_texto(texto: str) -> str:
    """Remove acentos e converte para MAIUSCULAS.

    Exemplo: 'Opção' -> 'OPCAO'
    Isso facilita comparacoes sem se preocupar com acentuacao.
    """
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return texto.upper()


def formatar_tempo(segundos: float) -> str:
    """Converte segundos para formato legivel (ex: 2min 05s)."""
    minutos = int(segundos // 60)
    seg = int(segundos % 60)
    if minutos > 0:
        return f"{minutos}min {seg:02d}s"
    return f"{seg}s"


# ============================================================
# ETAPA 1: DIVISAO DE PDFS GRANDES
# ============================================================

def dividir_pdfs_grandes(pasta: Path, max_paginas: int) -> tuple[list[Path], list[Path]]:
    """Verifica cada PDF da pasta e divide os que forem grandes demais.

    Usa caminhos absolutos para evitar problemas de 'arquivo nao encontrado'.
    Apos criar cada parte, faz flush + fsync e verifica que o arquivo existe.

    Retorna:
      1) Todos os PDFs prontos para processar (originais pequenos + partes)
      2) Lista dos arquivos temporarios criados (para apagar depois)
    """
    # Resolve para caminho absoluto (evita problemas com CWD / OneDrive)
    pasta_abs = pasta.resolve()
    arquivos_originais = sorted(pasta_abs.glob("*.pdf"))
    pdfs_para_processar: list[Path] = []
    arquivos_temporarios: list[Path] = []

    for caminho_pdf in arquivos_originais:
        # Pula arquivos que ja sao partes de uma divisao anterior
        if "_parte" in caminho_pdf.stem:
            continue

        try:
            reader = PdfReader(caminho_pdf)
            total_paginas = len(reader.pages)
        except Exception as e:
            print(f"  [ERRO] {caminho_pdf.name}: {e}")
            continue

        if total_paginas <= max_paginas:
            # PDF pequeno - usa direto
            print(f"  {caminho_pdf.name}: {total_paginas} pag")
            pdfs_para_processar.append(caminho_pdf)
        else:
            # PDF grande - divide em partes
            total_partes = (total_paginas + max_paginas - 1) // max_paginas
            print(
                f"  {caminho_pdf.name}: {total_paginas} pag "
                f"-> dividindo em {total_partes} partes"
            )

            for i in range(total_partes):
                writer = PdfWriter()
                inicio = i * max_paginas
                fim = min((i + 1) * max_paginas, total_paginas)

                for pg in range(inicio, fim):
                    writer.add_page(reader.pages[pg])

                # Usa caminho absoluto para a parte
                nome_parte = caminho_pdf.parent / f"{caminho_pdf.stem}_parte{i + 1:02d}.pdf"
                with open(nome_parte, "wb") as f:
                    writer.write(f)
                    f.flush()
                    os.fsync(f.fileno())  # Garante gravacao no disco

                # Verificacao critica: confirma que o arquivo existe e nao esta vazio
                if not nome_parte.exists() or nome_parte.stat().st_size == 0:
                    print(f"    [ERRO] Falha ao criar {nome_parte.name} - pulando")
                    continue

                pdfs_para_processar.append(nome_parte)
                arquivos_temporarios.append(nome_parte)

    return pdfs_para_processar, arquivos_temporarios


# ============================================================
# ETAPA 2: IDENTIFICACAO DA CORRETORA
# ============================================================

def extrair_texto_primeira_pagina(caminho_pdf: Path) -> str:
    """Le o texto da primeira pagina do PDF.

    Usado para descobrir qual corretora emitiu a nota.
    Nao usa OCR - le apenas texto nativo (embutido no PDF).
    """
    try:
        with pdfplumber.open(caminho_pdf) as pdf:
            if not pdf.pages:
                return ""
            return pdf.pages[0].extract_text() or ""
    except Exception:
        return ""


def identificar_corretora(texto: str) -> str:
    """Descobre qual corretora emitiu a nota a partir do texto da primeira pagina.

    Procura palavras-chave no texto:
      - Contem 'ATIVA' -> corretora Ativa
      - Contem 'TERRA' -> corretora Terra
      - Contem 'RICO'  -> corretora Rico

    Retorna: 'ATIVA', 'TERRA', 'RICO', 'SEM_TEXTO' ou 'DESCONHECIDO'
    """
    if not texto.strip():
        return "SEM_TEXTO"

    texto_normalizado = normalizar_texto(texto)

    if "ATIVA" in texto_normalizado:
        return "ATIVA"
    if "TERRA" in texto_normalizado:
        return "TERRA"
    if "RICO" in texto_normalizado:
        return "RICO"

    return "DESCONHECIDO"


# ============================================================
# ETAPA 3: PROCESSAMENTO DE UM PDF (executado em paralelo)
# ============================================================

def processar_um_pdf(caminho_pdf: Path) -> tuple[str | None, list[dict], str]:
    """Processa um unico arquivo PDF do inicio ao fim.

    NAO imprime nada no terminal (para nao atrapalhar a barra de progresso).
    Retorna:
      - nome_base: nome do arquivo original (sem _parteNN), ou None se falhou
      - registros: lista de dicionarios com os dados extraidos
      - status: mensagem de status (OK, AVISO ou ERRO)
    """
    # Verifica se o arquivo realmente existe antes de tentar abrir
    if not caminho_pdf.exists():
        return None, [], f"[ERRO] Arquivo nao encontrado: {caminho_pdf.name}"

    texto_primeira_pagina = extrair_texto_primeira_pagina(caminho_pdf)
    corretora = identificar_corretora(texto_primeira_pagina)

    if corretora == "SEM_TEXTO":
        return None, [], f"[AVISO] Sem texto extraivel: {caminho_pdf.name}"

    processador = PROCESSADORES.get(corretora)
    if not processador:
        return None, [], f"[AVISO] Corretora desconhecida: {caminho_pdf.name}"

    registros = processador(caminho_pdf)

    if not registros:
        return None, [], f"[AVISO] Nenhuma linha reconhecida: {caminho_pdf.name}"

    # Corrige numeracao de pagina para PDFs divididos
    if "_parte" in caminho_pdf.stem:
        partes = caminho_pdf.stem.rsplit("_parte", 1)
        if len(partes) == 2 and partes[1].isdigit():
            indice_parte = int(partes[1]) - 1
            offset = indice_parte * MAX_PAGINAS_PDF
            for r in registros:
                if isinstance(r.get("pagina"), int):
                    r["pagina"] += offset

    nome_base = caminho_pdf.stem
    if "_parte" in nome_base:
        nome_base = nome_base.rsplit("_parte", 1)[0]

    return nome_base, registros, f"OK ({corretora}, {len(registros)} linhas)"


# ============================================================
# ETAPA 4: GERACAO DOS ARQUIVOS EXCEL
# ============================================================

def salvar_excel(nome_base: str, registros: list[dict]) -> list[str]:
    """Salva os registros em arquivo(s) Excel. Retorna nomes dos arquivos gerados."""
    df = pd.DataFrame(registros)
    df = df.reindex(columns=COLUNAS_EXCEL)
    gerados = []

    if len(df) <= MAX_LINHAS_POR_EXCEL:
        caminho_excel = PASTA_EXCELS / f"{nome_base}.xlsx"
        df.to_excel(caminho_excel, index=False)
        gerados.append(caminho_excel.name)
    else:
        total_partes = (len(df) + MAX_LINHAS_POR_EXCEL - 1) // MAX_LINHAS_POR_EXCEL
        for i in range(total_partes):
            inicio = i * MAX_LINHAS_POR_EXCEL
            fim = (i + 1) * MAX_LINHAS_POR_EXCEL
            parte = df.iloc[inicio:fim]
            caminho_parte = PASTA_EXCELS / f"{nome_base}_parte{i + 1:02d}.xlsx"
            parte.to_excel(caminho_parte, index=False)
            gerados.append(caminho_parte.name)

    return gerados


# ============================================================
# FUNCAO PRINCIPAL - ORQUESTRA TUDO
# ============================================================

def main() -> None:
    """Funcao principal que coordena todo o processamento."""
    inicio_execucao = time.perf_counter()

    if not PASTA_PDFS.exists():
        print(f"A pasta '{PASTA_PDFS}' nao existe.")
        return

    # ---- Cabecalho ----
    print("=" * 55)
    print("  EXTRATOR DE NOTAS DE CORRETAGEM")
    print("=" * 55)

    # ---- Etapa 1: Verificar e dividir PDFs grandes ----
    print(f"\nVerificando PDFs (limite: {MAX_PAGINAS_PDF} pag por arquivo)...\n")

    arquivos_pdf, arquivos_temporarios = dividir_pdfs_grandes(
        PASTA_PDFS, MAX_PAGINAS_PDF
    )

    if not arquivos_pdf:
        print("Nenhum PDF encontrado na pasta 'pdfs'.")
        return

    # Resumo da divisao
    originais = sum(1 for p in arquivos_pdf if "_parte" not in p.stem)
    partes = len(arquivos_pdf) - originais
    print(
        f"\n  {originais} PDF(s) direto(s) + {partes} parte(s) dividida(s)"
        f" = {len(arquivos_pdf)} arquivo(s) para processar"
    )

    PASTA_EXCELS.mkdir(parents=True, exist_ok=True)

    # ---- Etapa 2: Processar todos os PDFs em paralelo ----
    print(f"\nProcessando com {MAX_WORKERS} processo(s) em paralelo...\n")

    registros_por_pdf: dict[str, list[dict]] = {}
    total_geral = 0
    avisos: list[str] = []
    erros: list[str] = []

    with ProcessPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futuros = {
            executor.submit(processar_um_pdf, pdf): pdf
            for pdf in arquivos_pdf
        }

        # Barra de progresso (tqdm se disponivel, senao fallback simples)
        if tqdm:
            barra = tqdm(
                total=len(futuros),
                desc="  Extraindo dados",
                unit="pdf",
                bar_format="{l_bar}{bar:30}{r_bar}",
                file=sys.stdout,
            )
        else:
            barra = None
            print(f"  Processando 0/{len(futuros)}...", end="", flush=True)

        concluidos = 0
        for futuro in as_completed(futuros):
            nome_base, registros, status = futuro.result()
            concluidos += 1

            if nome_base and registros:
                total_geral += len(registros)
                registros_por_pdf.setdefault(nome_base, []).extend(registros)

            # Coleta avisos e erros para mostrar depois da barra
            if status.startswith("[ERRO]"):
                erros.append(status)
            elif status.startswith("[AVISO]"):
                avisos.append(status)

            if barra:
                barra.update(1)
            else:
                print(f"\r  Processando {concluidos}/{len(futuros)}...", end="", flush=True)

        if barra:
            barra.close()
        else:
            print()  # nova linha apos o progresso

    # ---- Mostrar avisos e erros (depois da barra) ----
    if erros:
        print(f"\n  {len(erros)} erro(s):")
        for e in erros:
            print(f"    {e}")
    if avisos:
        print(f"\n  {len(avisos)} aviso(s):")
        for a in avisos:
            print(f"    {a}")

    # ---- Etapa 3: Gerar Excels ----
    if registros_por_pdf:
        print(f"\nGerando Excel(s)...")
        for nome_base, todos_registros in registros_por_pdf.items():
            excels = salvar_excel(nome_base, todos_registros)
            for ex in excels:
                print(f"  -> {ex} ({len(todos_registros):,} linhas)")

        # ---- Etapa 3b: Gerar Excel consolidado com todos os registros ----
        todos_os_registros = [r for registros in registros_por_pdf.values() for r in registros]
        df_consolidado = pd.DataFrame(todos_os_registros)
        df_consolidado = df_consolidado.reindex(columns=COLUNAS_EXCEL)
        caminho_consolidado = PASTA_EXCELS / "CONSOLIDADO.xlsx"
        df_consolidado.to_excel(caminho_consolidado, index=False)
        print(f"  -> CONSOLIDADO.xlsx ({len(df_consolidado):,} linhas no total)")
    else:
        print("\nNenhum registro extraido de nenhum PDF.")

    # ---- Etapa 4: Limpar arquivos temporarios ----
    for tmp in arquivos_temporarios:
        try:
            tmp.unlink()
        except OSError:
            pass

    # ---- Resultado final ----
    fim_execucao = time.perf_counter()
    tempo = formatar_tempo(fim_execucao - inicio_execucao)
    print(f"\n{'=' * 55}")
    print(f"  Concluido! {total_geral:,} linhas extraidas em {tempo}")
    print(f"{'=' * 55}")

    # Abre a pasta do Excel para facilitar o usuario (Windows)
    pasta_excel_abs = PASTA_EXCELS.resolve()
    if registros_por_pdf and pasta_excel_abs.exists():
        try:
            os.startfile(pasta_excel_abs)
        except Exception:
            pass


if __name__ == "__main__":
    main()