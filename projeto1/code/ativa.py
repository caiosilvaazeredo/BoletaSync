"""
ativa.py - Processador de notas de corretagem da corretora ATIVA.

Este modulo sabe ler PDFs de notas de corretagem emitidas pela Ativa
e extrair todas as linhas de negociacao (compra/venda de acoes, opcoes, etc).

Estrutura de uma pagina tipica da nota Ativa:
  ┌─────────────────────────────────────────────┐
  │  Cabecalho: Nr. Nota, Folha, Data Pregao    │  <- "tabela pequena"
  ├─────────────────────────────────────────────┤
  │  Negociacao  C/V  Tipo Mercado  Prazo ...   │
  │  1-BOVESPA   V   OPCAO DE COMPRA  01/26 .. │  <- "tabelona" (dados)
  │  1-BOVESPA   C   VISTA           ...       │
  └─────────────────────────────────────────────┘
"""

from pathlib import Path
import re
import pdfplumber
import unicodedata


def normalizar_texto(texto: str) -> str:
    """Remove acentos e converte para MAIUSCULAS.

    Exemplo: 'Opção de Compra' -> 'OPCAO DE COMPRA'
    Isso permite comparar textos sem se preocupar com acentuacao.
    """
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return texto.upper()


def extrair_tabela_pequena(texto: str) -> dict:
    """Extrai Nr Nota, Folha e Data Pregao do cabecalho da pagina.

    Essas informacoes ficam no topo de cada pagina da nota e sao
    as mesmas para todas as linhas daquela pagina.

    Exemplo de cabecalho:
      NR. NOTA  FOLHA  DATA PREGAO
      86591     1      01/12/2025

    Retorna um dicionario com as 3 informacoes (ou None se nao encontrar).
    """
    resultado = {"nr_nota": None, "folha": None, "data_pregao": None}

    texto_norm = normalizar_texto(texto)

    # Tenta o layout mais comum: tudo em uma linha
    # NR. NOTA  FOLHA  DATA PREGAO
    # 86591     1      01/12/2025
    m_principal = re.search(
        r"NR\.?\s*NOTA\s+FOLHA(?:\s+DATA\s+PREGAO)?\s*(?:\n|\r\n?)\s*(\d+)\s+(\d+)\s+(\d{2}/\d{2}/\d{4})",
        texto_norm,
    )
    if m_principal:
        resultado["nr_nota"] = m_principal.group(1)
        resultado["folha"] = m_principal.group(2)
        resultado["data_pregao"] = m_principal.group(3)
        return resultado

    # Se o layout principal nao funcionou, tenta cada campo separadamente
    m_nota = re.search(r"NR\.?\s*NOTA\s*:?\s*(\d+)", texto_norm)
    if m_nota:
        resultado["nr_nota"] = m_nota.group(1)

    m_folha = re.search(r"FOLHA\s*:?\s*(\d+)", texto_norm)
    if m_folha:
        resultado["folha"] = m_folha.group(1)

    m_data = re.search(r"DATA\s*PREGAO\s*:?\s*(\d{2}/\d{2}/\d{4})", texto_norm)
    if m_data:
        resultado["data_pregao"] = m_data.group(1)

    return resultado


def limpar_linha_tabelona(linha: str) -> str:
    """Remove caracteres de separacao (|) e espacos extras de uma linha.

    Exemplo: '|  1-BOVESPA |  V  |' -> '1-BOVESPA V'
    """
    linha = linha.replace("|", " ")
    linha = re.sub(r"\s+", " ", linha).strip()
    return linha


# ============================================================
# REGEX PARA A "CAUDA" DE CADA LINHA DA TABELA
# ============================================================
# Cada linha de negociacao termina com: Quantidade  Preco  Valor  D/C
# Exemplo: 1000  0,500000  500,00  C
#
# Este regex captura esses 4 campos do final da linha.
_REGEX_CAUDA_NUMERICA = re.compile(
    r"(?P<quantidade>\d{1,3}(?:\.\d{3})*)\s+"          # Ex: 1.000 ou 6000
    r"(?P<preco_ajuste>\d{1,3}(?:\.\d{3})*,\d{6})\s+"  # Ex: 0,500000 (6 decimais)
    r"(?P<valor_operacao_ajuste>\d{1,3}(?:\.\d{3})*,\d{2})\s+"  # Ex: 500,00
    r"(?P<dc>[DC])$",                                    # D = Debito, C = Credito
    re.IGNORECASE,
)

# Tipos de titulo que podem aparecer nas notas
# ON = Ordinaria, PN = Preferencial, CI = CI, UNT = Units, etc.
_REGEX_TIPO_TITULO = r"(?:ON|PN|CI|PNA|PNB|UNT|UNITS?|DR\d)"


def _calcular_valor(preco_str: str, quantidade_str: str) -> str:
    """Calcula preco * quantidade e formata como moeda brasileira.

    Usado para verificar se o valor que veio do PDF esta correto.
    Se o PDF diz '500,00' mas preco * quantidade da '600,00',
    usamos o valor calculado (mais confiavel).

    Exemplo: preco='0,50', quantidade='1000' -> '500,00'
    """
    try:
        # Converte de formato brasileiro (1.500,00) para float (1500.00)
        preco = float(preco_str.replace(".", "").replace(",", "."))
        quantidade = int(quantidade_str.replace(".", ""))
        valor = preco * quantidade
        # Formata de volta para o formato brasileiro
        if valor >= 1000:
            return f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        return f"{valor:.2f}".replace(".", ",")
    except (ValueError, ZeroDivisionError):
        return "?"


def _normalizar_tipo_mercado(tipo: str | None) -> str | None:
    """Padroniza o nome do tipo de mercado.

    Diferentes PDFs podem escrever o mesmo tipo de formas diferentes.
    Esta funcao garante que sempre teremos o mesmo texto:
      'OPCAO DE COMPRA', 'OPCAO DE VENDA' ou 'VISTA'
    """
    if not tipo:
        return tipo

    t = normalizar_texto(tipo)
    t = re.sub(r"\s+", " ", t).strip()

    if "OPCAO" in t and "COMPRA" in t:
        return "OPCAO DE COMPRA"
    if "OPCAO" in t and "VENDA" in t:
        return "OPCAO DE VENDA"
    if t.startswith("VISTA"):
        return "VISTA"

    return t


# Caracteres usados na coluna "Obs (*)" das notas.
# Cada caractere tem um significado (ex: # = Operacao day-trade).
# Se nao conseguir ler a legenda do PDF, usa esses como padrao.
_OBS_FALLBACK = set("AT2CI#P@8HDXFYBL")


def extrair_legenda_obs(texto: str) -> set[str]:
    """Extrai os caracteres validos da coluna Obs (*) a partir da legenda do PDF.

    No rodape da nota existe uma legenda tipo:
      # - Negocio direto
      D - Day-trade
      H - Home broker

    Esta funcao le esses caracteres para saber quais sao validos.
    """
    texto_norm = normalizar_texto(texto)
    # Procura o padrao: LETRA + " - " + descricao
    matches = re.findall(r"(?:^|\s)([A-Z0-9#@])\s+-\s+", texto_norm)
    if matches:
        return set(matches)
    return _OBS_FALLBACK


def _extrair_linhas_candidatas_tabelao(texto: str) -> list[str]:
    """Filtra apenas as linhas do texto que parecem ser dados da tabela.

    Percorre todas as linhas da pagina e mantem somente aquelas
    que terminam com o padrao numerico (quantidade, preco, valor, D/C).
    As demais linhas (cabecalho, rodape, texto livre) sao descartadas.
    """
    linhas = []
    for bruta in texto.splitlines():
        limpa = limpar_linha_tabelona(bruta)
        if not limpa:
            continue

        normalizada = normalizar_texto(limpa)
        # So mantem linhas que terminam com quantidade + preco + valor + D/C
        if _REGEX_CAUDA_NUMERICA.search(normalizada):
            linhas.append(normalizada)

    return linhas


def _parse_linha_tabelao(linha: str, obs_validos: set[str] | None = None) -> dict | None:
    """Desmonta uma linha da tabela e extrai cada campo individualmente.

    Uma linha tipica (ja normalizada) seria:
      '1-BOVESPA V OPCAO DE COMPRA 01/26 BBDCA200W2 PN 19,96 BBDCE /EJ # 1000 0,500000 500,00 C'

    Esta funcao separa isso em:
      negociacao='1-BOVESPA', cv='V', tipo_mercado='OPCAO DE COMPRA',
      prazo='01/26', codigo='BBDCA200W2', tipo_titulo='PN',
      strike='19,96', ativo='BBDCE', quantidade='1000',
      preco_ajuste='0,500000', valor_operacao_ajuste='500,00', dc='C'

    Retorna None se nao conseguir entender a linha.
    """
    # Primeiro, extrai a "cauda" numerica (quantidade, preco, valor, D/C)
    m_tail = _REGEX_CAUDA_NUMERICA.search(linha)
    if not m_tail:
        return None

    quantidade = m_tail.group("quantidade")
    preco = m_tail.group("preco_ajuste")
    valor_extraido = m_tail.group("valor_operacao_ajuste")
    dc = m_tail.group("dc").upper()

    # A "cabeca" e tudo que vem antes da cauda numerica
    cabeca = linha[:m_tail.start()].strip()
    negociacao = None
    obs = None

    # ---- Tenta extrair os campos da cabeca ----

    # Estrategia 1: Ancora por "LISTA" + tipo de mercado
    # Em algumas notas Ativa, o texto vem colado: "LISTADCO" = "LISTA" + "D" + "CO"
    m_lista_tipo = re.search(r"LISTA(?P<miolo>[A-Z]*)\s+(?P<tipo>OPCAO DE COMPRA|OPCAO DE VENDA|VISTA)", cabeca)
    if m_lista_tipo:
        miolo = m_lista_tipo.group("miolo")
        prefixo_negociacao = cabeca[:m_lista_tipo.start("tipo")].strip()

        # Extrai o nome da negociacao (ex: 1-BOVESPA LISTA)
        m_neg = re.search(r"^.*?\bLISTA", prefixo_negociacao)
        negociacao = m_neg.group(0).strip() if m_neg else prefixo_negociacao

        # Tenta encontrar C (Compra) ou V (Venda) no prefixo
        m_cv_prefixo = re.search(r"\b([CV])\b", prefixo_negociacao)
        if m_cv_prefixo:
            cv = m_cv_prefixo.group(1).upper()
        elif "V" in miolo:
            cv = "V"  # "LISTADVO" -> V (Venda)
        elif "C" in miolo:
            cv = "C"  # "LISTADCO" -> C (Compra)
        else:
            cv = None
        resto = cabeca[m_lista_tipo.start("tipo"):].strip()
    else:
        # Estrategia 2 (fallback): procura C ou V isolado na linha
        m_cv = re.search(r"\b(?P<cv>[CV])\b", cabeca)
        if not m_cv:
            return None
        cv = m_cv.group("cv").upper()
        negociacao = cabeca[:m_cv.start()].strip() or None
        resto = cabeca[m_cv.end():].strip()

    if not cv:
        return None

    # Inicializa os campos que serao extraidos do "resto" da cabeca
    tipo_mercado = None
    prazo = None
    codigo = None
    tipo_titulo = None
    strike = None
    ativo = None

    # Identifica o tipo de mercado pelo prefixo do resto
    if resto.startswith("OPCAO DE COMPRA"):
        tipo_mercado = "OPCAO DE COMPRA"
        resto = resto[len("OPCAO DE COMPRA"):].strip()
    elif resto.startswith("OPCAO DE VENDA"):
        tipo_mercado = "OPCAO DE VENDA"
        resto = resto[len("OPCAO DE VENDA"):].strip()
    elif resto.startswith("VISTA"):
        tipo_mercado = "VISTA"
        resto = resto[len("VISTA"):].strip()

    # Prazo (ex: 01/26) - pode nao existir para VISTA
    m_prazo = re.search(r"\b(\d{2}/\d{2})\b", resto)
    if m_prazo:
        prazo = m_prazo.group(1)
        if not tipo_mercado:
            tipo_mercado = resto[:m_prazo.start()].strip() or "OUTRO"
        resto = resto[m_prazo.end():].strip()
    elif not tipo_mercado:
        tipo_mercado = "OUTRO"

    # Codigo do ativo (ex: BBDCA200W2) - vem logo apos o prazo
    m_codigo = re.match(r"^(?P<codigo>[A-Z0-9]+)\s*(?P<suf>[A-Z]\d)?\s*(?P<resto>.*)$", resto)
    if m_codigo:
        codigo = m_codigo.group("codigo")
        # Alguns codigos tem sufixo separado (ex: W4)
        if m_codigo.group("suf"):
            codigo = f"{codigo}{m_codigo.group('suf')}"
        resto = m_codigo.group("resto").strip()

    # Especificacao do titulo: tipo(ON/PN) + strike(19,96) + ativo(BBDCE) + obs(#)
    _obs_chars = obs_validos or _OBS_FALLBACK
    _obs_class = re.escape("".join(_obs_chars))
    m_espec = re.search(
        rf"(?P<tipo_titulo>{_REGEX_TIPO_TITULO})\s+"
        r"(?P<strike>\d{1,3}(?:\.\d{3})*,\d{2})\s+"
        r"(?P<ativo>[A-Z0-9]+)"
        r"(?:\s+(?:FM(?:/[A-Z0-9#]+)?|/[A-Z0-9#]+))?"
        rf"(?:\s+(?P<obs>[{_obs_class}]))?"
        r"\s*$",
        resto,
    )
    if m_espec:
        tipo_titulo = m_espec.group("tipo_titulo")
        strike = m_espec.group("strike")
        ativo = m_espec.group("ativo").replace(" ", "")
        obs = m_espec.group("obs")
    elif tipo_mercado == "VISTA":
        # Em VISTA, nem sempre existe strike; ativo costuma ser = codigo
        m_tipo = re.search(rf"\b({_REGEX_TIPO_TITULO})\b", resto)
        if m_tipo:
            tipo_titulo = m_tipo.group(1)
        ativo = codigo

    # Verifica se o valor do PDF bate com preco * quantidade
    valor_calculado = _calcular_valor(preco, quantidade)
    valor_final = valor_extraido if valor_extraido == valor_calculado else valor_calculado

    return {
        "negociacao": negociacao,
        "cv": cv,
        "tipo_mercado": _normalizar_tipo_mercado(tipo_mercado),
        "prazo": prazo,
        "codigo": codigo,
        "tipo_titulo": tipo_titulo,
        "strike": strike,
        "ativo": ativo,
        "quantidade": quantidade,
        "preco_ajuste": preco,
        "valor_operacao_ajuste": valor_final,
        "dc": dc,
    }


def extrair_tabelona(texto: str, obs_validos: set[str] | None = None) -> list[dict]:
    """Extrai todas as linhas de negociacao de uma pagina.

    1. Filtra as linhas que parecem ser dados (tem cauda numerica)
    2. Desmonta cada linha e extrai os campos
    3. Retorna a lista de registros extraidos
    """
    registros = []

    for linha in _extrair_linhas_candidatas_tabelao(texto):
        registro = _parse_linha_tabelao(linha, obs_validos)
        if registro:
            registros.append(registro)

    return registros


def processar_pdf_ativa(caminho_pdf: Path, texto_primeira_pagina: str | None = None) -> list[dict]:
    """Funcao principal: processa um PDF inteiro da corretora Ativa.

    Para cada pagina do PDF:
      1. Extrai o cabecalho (nr nota, folha, data pregao)
      2. Extrai todas as linhas de negociacao
      3. Junta tudo em uma lista unica de registros

    Retorna a lista completa de registros do PDF.
    """
    registros = []

    try:
        with pdfplumber.open(caminho_pdf) as pdf:
            # Primeiro, procura a legenda de observacoes em todas as paginas
            # (geralmente fica no rodape da ultima pagina)
            obs_validos = _OBS_FALLBACK
            for pagina in pdf.pages:
                texto_tmp = pagina.extract_text() or ""
                if "(*) -" in texto_tmp or "Observa" in texto_tmp:
                    obs_validos = extrair_legenda_obs(texto_tmp)
                    break

            # Agora processa cada pagina do PDF
            for idx, pagina in enumerate(pdf.pages, start=1):
                texto_pagina = pagina.extract_text() or ""
                if not texto_pagina.strip():
                    continue  # Pagina em branco, pula

                # Extrai informacoes do cabecalho desta pagina
                dados_tabela_pequena = extrair_tabela_pequena(texto_pagina)

                # Extrai as linhas de negociacao desta pagina
                registros_pagina = extrair_tabelona(texto_pagina, obs_validos)

                # Adiciona informacoes de contexto a cada registro
                for r in registros_pagina:
                    r["arquivo_pdf"] = caminho_pdf.name  # Nome do arquivo
                    r["pagina"] = idx                     # Numero da pagina
                    r["nr_nota"] = dados_tabela_pequena["nr_nota"]
                    r["folha"] = dados_tabela_pequena["folha"]
                    r["data_pregao"] = dados_tabela_pequena["data_pregao"]

                registros.extend(registros_pagina)
    except Exception as e:
        print(f"Erro ao processar '{caminho_pdf.name}': {e}")

    return registros
