cria o ambiente
py -m venv .venv


ativa o ambiente
.venv\Scripts\activate


gravar no txt
pip freeze > requirements.txt


install
pip install -r requirements.txt


OCR para PDF escaneado (Windows)
1. Instale o Tesseract OCR (executável) no Windows.
2. Durante a instalação, habilite o idioma Portuguese (por).
3. Garanta que a pasta do Tesseract esteja no PATH (ex.: C:\Program Files\Tesseract-OCR).
4. Teste no terminal:
	tesseract --version


---

# Extrator de Notas de Corretagem - Documentação

## O que este projeto faz?

Este programa lê PDFs de **notas de corretagem** (aqueles documentos que as corretoras enviam
quando você compra ou vende ações/opções na bolsa) e extrai todas as operações para um **arquivo Excel**.

Corretoras suportadas:
- **Ativa**
- **Terra**
- **Rico**

## Como funciona, passo a passo

### 1. Divisão de PDFs grandes
Antes de processar, o programa verifica quantas páginas cada PDF tem.
Se um PDF for muito grande (mais de 50 páginas), ele é dividido em pedaços menores
para evitar que o programa trave por falta de memória.

### 2. Identificação da corretora
O programa lê a primeira página de cada PDF e procura palavras-chave
("ATIVA", "TERRA" ou "RICO") para descobrir qual corretora emitiu a nota.

### 3. Extração dos dados
Cada corretora tem seu próprio formato de nota. O programa usa o processador
correto para ler a tabela de negociações e extrair:
- **Negociação**: tipo de negociação (ex: 1-BOVESPA)
- **C/V**: se foi Compra ou Venda
- **Tipo de Mercado**: VISTA, OPÇÃO DE COMPRA, OPÇÃO DE VENDA
- **Prazo**: data de vencimento (ex: 01/26)
- **Código**: código do ativo (ex: BBDCA200W2)
- **Tipo de Título**: ON, PN, CI, etc.
- **Strike**: preço de exercício (para opções)
- **Ativo**: nome resumido (ex: BBDCE)
- **Quantidade**: quantas unidades foram negociadas
- **Preço/Ajuste**: preço unitário
- **Valor Operação**: valor total da operação
- **D/C**: se é Débito ou Crédito

### 4. Processamento em paralelo
Vários PDFs são processados ao mesmo tempo usando `ProcessPoolExecutor`,
que distribui o trabalho entre múltiplos processos do sistema operacional.
Isso aproveita todos os núcleos do processador e torna a execução
significativamente mais rápida. O número de processos é detectado
automaticamente com base no hardware do PC.

Uma barra de progresso (`tqdm`) mostra o andamento em tempo real.

### 5. Geração do Excel
Os dados extraídos são salvos em arquivos Excel na pasta `excels/`.
Se o Excel ficar muito grande (mais de 500.000 linhas), ele é dividido
automaticamente em partes menores para não corromper.

Ao final, a pasta `excels/` é aberta automaticamente no explorador de arquivos.

## Estrutura de arquivos

```
projeto/
├── main.py           # Programa principal (orquestra tudo)
├── ativa.py          # Processador para notas da corretora Ativa
├── terra.py          # Processador para notas da corretora Terra
├── rico.py           # Processador para notas da corretora Rico
├── requirements.txt  # Lista de bibliotecas necessárias
├── readme.md         # Este arquivo
├── pdfs/             # Pasta onde você coloca os PDFs de entrada
└── excels/           # Pasta onde os Excels são gerados (criada automaticamente)
```

## Como usar

1. Crie e ative o ambiente virtual (veja comandos acima).
2. Instale as dependências: `pip install -r requirements.txt`
3. Coloque os PDFs de notas de corretagem na pasta `pdfs/`.
4. Execute: `python main.py`
5. Os arquivos Excel serão gerados na pasta `excels/`.

## Configurações ajustáveis (no main.py)

| Configuração           | Valor padrão       | O que faz                                               |
|------------------------|-------------------:|---------------------------------------------------------|
| `MAX_PAGINAS_PDF`      |                 50 | PDFs com mais páginas são divididos automaticamente     |
| `MAX_LINHAS_POR_EXCEL` |            500.000 | Limite de linhas por arquivo Excel                      |
| `MAX_WORKERS`          | auto (CPU cores -1)| Quantos PDFs são processados ao mesmo tempo (detecta automaticamente) |

