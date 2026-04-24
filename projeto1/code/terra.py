"""
terra.py - Processador de notas de corretagem da corretora TERRA.

Este modulo sabe ler PDFs de notas de corretagem emitidas pela Terra
e extrair todas as linhas de negociacao (compra/venda de acoes, opcoes, etc).

A estrutura das notas da Terra e similar a da Ativa, porem com algumas
diferencas na formatacao (ex: o texto pode vir colado como "LISTADCO"
em vez de "LISTA C OPCAO DE COMPRA"). O regex e adaptado para isso.
"""

from pathlib import Path
import re
import pdfplumber
import unicodedata


def normalizar_texto(texto: str) -> str:
    """Remove acentos e converte para MAIUSCULAS.

    Exemplo: 'Opção de Compra' -> 'OPCAO DE COMPRA'
    """
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return texto.upper()


def extrair_tabela_pequena(texto: str) -> dict:
    """Extrai Nr Nota, Folha e Data Pregao do cabecalho da pagina.

    Essas informacoes ficam no topo de cada pagina e sao as mesmas
    para todas as linhas de negociacao daquela pagina.
    """
    resultado = {"nr_nota": None, "folha": None, "data_pregao": None}
    texto_norm = normalizar_texto(texto)

    # Tenta o layout principal (tudo numa sequencia)
    m_principal = re.search(
        r"NR\.?\s*NOTA\s+FOLHA(?:\s+DATA\s+PREGAO)?\s*(?:\n|\r\n?)\s*(\d+)\s+(\d+)\s+(\d{2}/\d{2}/\d{4})",
        texto_norm,
    )
    if m_principal:
        resultado["nr_nota"] = m_principal.group(1)
        resultado["folha"] = m_principal.group(2)
        resultado["data_pregao"] = m_principal.group(3)
        return resultado

    # Fallback: tenta cada campo separadamente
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


def limpar_linha(linha: str) -> str:
    """Remove separadores (|) e espacos extras de uma linha."""
    linha = linha.replace("|", " ")
    linha = re.sub(r"\s+", " ", linha).strip()
    return linha


# ============================================================
# REGEX PARA A "CAUDA" DE CADA LINHA DA TABELA
# ============================================================
# Cada linha de negociacao termina com: Quantidade  Preco  Valor  D/C
# Na Terra, o preco pode ter de 2 a 6 casas decimais.
_REGEX_CAUDA = re.compile(
    r"(?P<quantidade>\d+(?:\.\d{3})*)\s+"               # Ex: 1.000 ou 6000
    r"(?P<preco_ajuste>\d+(?:\.\d{3})*,\d{2,6})\s+"     # Ex: 0,50 ou 0,500000
    r"(?P<valor_operacao_ajuste>\d+(?:\.\d{3})*,\d{2})\s+"  # Ex: 500,00
    r"(?P<dc>[DC])$",                                     # D = Debito, C = Credito
    re.IGNORECASE,
)

# Tipos de titulo possiveis nas notas
_REGEX_TIPO_TITULO = r"(?:ON|PN|CI|PNA|PNB|UNT|UNITS?|DR\d)"

# Caracteres validos para a coluna "Obs (*)" como fallback
_OBS_FALLBACK = set("AT2CI#P@8HDXFYBL")


def _calcular_valor(preco_str: str, quantidade_str: str) -> str:
    """Calcula preco * quantidade e formata como moeda brasileira.

    Usado para verificar/corrigir o valor que veio do PDF.
    """
    try:
        preco = float(preco_str.replace(".", "").replace(",", "."))
        quantidade = int(quantidade_str.replace(".", ""))
        valor = preco * quantidade
        if valor >= 1000:
            return f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        return f"{valor:.2f}".replace(".", ",")
    except (ValueError, ZeroDivisionError):
        return "?"


def _normalizar_tipo_mercado(tipo: str | None) -> str | None:
    """Padroniza o nome do tipo de mercado para um formato unico."""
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


def extrair_legenda_obs(texto: str) -> set[str]:
    """Extrai os caracteres validos da coluna Obs (*) da legenda do PDF."""
    texto_norm = normalizar_texto(texto)
    matches = re.findall(r"(?:^|\s)([A-Z0-9#@])\s+-\s+", texto_norm)
    if matches:
        return set(matches)
    return _OBS_FALLBACK


def _extrair_linhas_candidatas(texto: str) -> list[str]:
    """Filtra apenas as linhas que parecem ser dados da tabela de negociacoes.

    Mantem somente linhas que terminam com o padrao numerico
    (quantidade + preco + valor + D/C).
    """
    linhas = []
    for bruta in texto.splitlines():
        limpa = limpar_linha(bruta)
        if not limpa:
            continue
        normalizada = normalizar_texto(limpa)
        if _REGEX_CAUDA.search(normalizada):
            linhas.append(normalizada)
    return linhas


def _parse_linha(linha: str, obs_validos: set[str] | None = None) -> dict | None:
    """Desmonta uma linha da tabela e extrai cada campo.

    Funciona de forma similar ao da Ativa, mas adaptado para peculiaridades
    da Terra (ex: texto colado como LISTADCO, LISTADVO).

    Retorna None se nao conseguir entender a linha.
    """
    # Extrai a cauda numerica (quantidade, preco, valor, D/C)
    m_tail = _REGEX_CAUDA.search(linha)
    if not m_tail:
        return None

    quantidade = m_tail.group("quantidade")
    preco = m_tail.group("preco_ajuste")
    valor_extraido = m_tail.group("valor_operacao_ajuste")
    dc = m_tail.group("dc").upper()

    # Tudo antes da cauda numerica e a "cabeca" da linha
    cabeca = linha[:m_tail.start()].strip()
    negociacao = None

    # Estrategia 1: Ancora por LISTA + tipo de mercado
    # Na Terra, o texto pode vir colado: "LISTADCO" = LISTA + D + CO (Compra)
    m_lista_tipo = re.search(r"LISTA(?P<miolo>[A-Z]*)\s+(?P<tipo>OPCAO DE COMPRA|OPCAO DE VENDA|VISTA)", cabeca)
    if m_lista_tipo:
        miolo = m_lista_tipo.group("miolo")
        prefixo_negociacao = cabeca[:m_lista_tipo.start("tipo")].strip()

        m_neg = re.search(r"^.*?\bLISTA", prefixo_negociacao)
        negociacao = m_neg.group(0).strip() if m_neg else prefixo_negociacao

        # Identifica C (Compra) ou V (Venda)
        m_cv_prefixo = re.search(r"\b([CV])\b", prefixo_negociacao)
        if m_cv_prefixo:
            cv = m_cv_prefixo.group(1).upper()
        elif "V" in miolo:
            cv = "V"
        elif "C" in miolo:
            cv = "C"
        else:
            cv = None
        resto = cabeca[m_lista_tipo.start("tipo"):].strip()
    else:
        # Estrategia 2 (fallback): Terra 55986 usa "B3 RV LIS C/V ..."
        m_cv = re.search(r"\b(?P<cv>[CV])\b", cabeca)
        if not m_cv:
            return None
        cv = m_cv.group("cv").upper()
        negociacao = cabeca[:m_cv.start()].strip() or None
        resto = cabeca[m_cv.end():].strip()

    if not cv:
        return None

    # Extrai os demais campos do "resto" da cabeca
    tipo_mercado = None
    prazo = None
    codigo = None
    tipo_titulo = None
    strike = None
    ativo = None

    # Tipo de mercado
    if resto.startswith("OPCAO DE COMPRA"):
        tipo_mercado = "OPCAO DE COMPRA"
        resto = resto[len("OPCAO DE COMPRA"):].strip()
    elif resto.startswith("OPCAO DE VENDA"):
        tipo_mercado = "OPCAO DE VENDA"
        resto = resto[len("OPCAO DE VENDA"):].strip()
    elif resto.startswith("VISTA"):
        tipo_mercado = "VISTA"
        resto = resto[len("VISTA"):].strip()

    # Prazo (ex: 01/26)
    m_prazo = re.search(r"\b(\d{2}/\d{2})\b", resto)
    if m_prazo:
        prazo = m_prazo.group(1)
        if not tipo_mercado:
            tipo_mercado = resto[:m_prazo.start()].strip() or "OUTRO"
        resto = resto[m_prazo.end():].strip()
    elif not tipo_mercado:
        tipo_mercado = "OUTRO"

    # Codigo do ativo (ex: BBDCA200W2)
    m_codigo = re.match(r"^(?P<codigo>[A-Z0-9]+)\s*(?P<suf>[A-Z]\d)?\s*(?P<resto>.*)$", resto)
    if m_codigo:
        codigo = m_codigo.group("codigo")
        if m_codigo.group("suf"):
            codigo = f"{codigo}{m_codigo.group('suf')}"
        resto = m_codigo.group("resto").strip()

    # Especificacao: tipo_titulo + strike + ativo + obs
    _obs_chars = obs_validos or _OBS_FALLBACK
    _obs_class = re.escape("".join(_obs_chars))
    m_espec = re.search(
        rf"(?P<tipo_titulo>{_REGEX_TIPO_TITULO})\s+"
        r"(?P<strike>\d{1,3}(?:\.\d{3})*,\d{2})\s+"
        r"(?P<ativo>[A-Z0-9]+)"
        r"(?:\s+(?:FM(?:/[A-Z0-9#]+)?|/[A-Z0-9#]+))?"
        rf"(?:\s+[{_obs_class}]+)?"
        r"\s*$",
        resto,
    )
    if m_espec:
        tipo_titulo = m_espec.group("tipo_titulo")
        strike = m_espec.group("strike")
        ativo = m_espec.group("ativo").replace(" ", "")
    elif tipo_mercado == "VISTA":
        m_tipo = re.search(rf"\b({_REGEX_TIPO_TITULO})\b", resto)
        if m_tipo:
            tipo_titulo = m_tipo.group(1)
        ativo = codigo

    # Verificacao do valor: usa o calculado se for diferente do extraido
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

    1. Filtra linhas que parecem ser dados (tem cauda numerica)
    2. Desmonta cada linha e extrai os campos
    3. Retorna a lista de registros
    """
    registros = []
    for linha in _extrair_linhas_candidatas(texto):
        registro = _parse_linha(linha, obs_validos)
        if registro:
            registros.append(registro)
    return registros


def processar_pdf_terra(caminho_pdf: Path) -> list[dict]:
    """Funcao principal: processa um PDF inteiro da corretora Terra.

    Para cada pagina:
      1. Extrai cabecalho (nr nota, folha, data pregao)
      2. Extrai linhas de negociacao
      3. Junta tudo em uma lista unica

    Retorna a lista completa de registros do PDF.
    """
    registros = []
    try:
        with pdfplumber.open(caminho_pdf) as pdf:
            # Procura a legenda de observacoes (geralmente no rodape)
            obs_validos = _OBS_FALLBACK
            for pagina in pdf.pages:
                texto_tmp = pagina.extract_text() or ""
                if "(*) -" in texto_tmp or "Observa" in texto_tmp:
                    obs_validos = extrair_legenda_obs(texto_tmp)
                    break

            # Processa cada pagina do PDF
            for idx, pagina in enumerate(pdf.pages, start=1):
                texto_pagina = pagina.extract_text() or ""
                if not texto_pagina.strip():
                    continue  # Pagina em branco

                # Extrai cabecalho e linhas de negociacao
                dados_tabela_pequena = extrair_tabela_pequena(texto_pagina)
                registros_pagina = extrair_tabelona(texto_pagina, obs_validos)

                # Adiciona contexto a cada registro
                for r in registros_pagina:
                    r["arquivo_pdf"] = caminho_pdf.name
                    r["pagina"] = idx
                    r["nr_nota"] = dados_tabela_pequena["nr_nota"]
                    r["folha"] = dados_tabela_pequena["folha"]
                    r["data_pregao"] = dados_tabela_pequena["data_pregao"]

                registros.extend(registros_pagina)
    except Exception as e:
        print(f"Erro ao processar '{caminho_pdf.name}': {e}")

    return registros
