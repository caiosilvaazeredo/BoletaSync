# Extrator de Operacoes de Opcoes (PDF -> Excel)

Programa em Python que le PDFs de **Relatorio Mensal** de corretoras de valores e extrai automaticamente as tabelas de operacoes de opcoes, gerando um arquivo Excel organizado.

---

## O que o programa faz

1. Procura todos os arquivos `.pdf` dentro da pasta `pdf/`
2. Abre cada PDF e percorre **todas as paginas**, uma por uma
3. Em cada pagina, verifica se o cabecalho contem uma dessas secoes:
   - **Opcoes de Compra** (operacoes com opcoes de compra / CALL)
   - **Opcoes de Venda** (operacoes com opcoes de venda / PUT)
4. Se for uma secao de interesse, extrai os dados da tabela usando **expressao regular** (regex)
5. Para de ler quando encontra a palavra **"Disclaimer"** (fim da tabela)
6. Gera um arquivo Excel (`.xlsx`) na pasta `excels/`, com **uma aba por secao**

### Colunas do Excel gerado

Cada linha no Excel contem 18 colunas:

| Coluna | Descricao |
|--------|-----------|
| arquivo | Nome do PDF de origem |
| pagina | Numero da pagina no PDF |
| secao | "Opcoes de Compra" ou "Opcoes de Venda" |
| corretora | Nome da corretora (ex: TERRA, ATIVA) |
| ticker | Codigo do ativo (ex: ABEVA124) |
| ativo | Nome completo do ativo |
| data_liquidacao | Data da liquidacao (dd/mm/aaaa) |
| cv_liquidacao | C = Compra, V = Venda |
| qtd_liquidacao | Quantidade negociada |
| preco_liquidacao | Preco unitario (R$) |
| total_liquidacao | Valor total (R$) |
| data_estoque | Data no estoque |
| cv_estoque | C = Compra, V = Venda |
| qtd_estoque | Quantidade no estoque |
| preco_estoque | Preco unitario no estoque (R$) |
| total_estoque | Valor total no estoque (R$) |
| resultado_comum | Resultado da operacao (lucro/prejuizo) |
| resultado_daytrade | Resultado de daytrade (ou "-") |

---

## Estrutura do projeto

```
projeto2/
├── main.py              # Codigo principal do programa
├── requirements.txt     # Lista de bibliotecas necessarias
├── readme.md            # Este arquivo (documentacao)
├── pdf/                 # Coloque aqui os PDFs de entrada
│   └── Relatorio_mensal.pdf
├── excels/              # Pasta criada automaticamente com os Excels gerados
│   └── Relatorio_mensal.xlsx
└── .venv/               # Ambiente virtual Python (criado por voce)
```

---

## Como configurar e rodar (passo a passo)

### Pre-requisito: ter o Python instalado

Baixe e instale o Python em [python.org/downloads](https://www.python.org/downloads/).

> Durante a instalacao, **marque a opcao "Add Python to PATH"**.

Para verificar se o Python esta instalado, abra o **PowerShell** (ou Prompt de Comando) e digite:

```powershell
py --version
```

Deve aparecer algo como `Python 3.14.3` (ou outra versao 3.x).

---

### Passo 1: Abrir o terminal na pasta do projeto

Abra o **PowerShell** e navegue ate a pasta do projeto:

```powershell
cd "C:\caminho\para\a\pasta\projeto2"
```

> Substitua pelo caminho real da pasta no seu computador.

---

### Passo 2: Criar o ambiente virtual (venv)

O ambiente virtual isola as bibliotecas do projeto, evitando conflitos com outros programas Python.

```powershell
py -m venv .venv
```

Isso cria uma pasta `.venv/` dentro do projeto.

---

### Passo 3: Ativar o ambiente virtual

```powershell
.\.venv\Scripts\activate
```

Voce sabera que esta ativado quando aparecer `(.venv)` no inicio da linha do terminal:

```
(.venv) PS C:\...\projeto2>
```

> **Importante:** Sempre ative o ambiente virtual antes de instalar bibliotecas ou rodar o programa.

---

### Passo 4: Instalar as bibliotecas

Com o ambiente virtual ativo, instale as dependencias:

```powershell
pip install -r requirements.txt
```

Isso instala automaticamente todas as bibliotecas listadas no arquivo `requirements.txt`:

- **pdfplumber** — le e extrai texto de arquivos PDF
- **pandas** — manipula dados em tabelas (DataFrames)
- **openpyxl** — gera arquivos Excel (.xlsx)
- **tqdm** — mostra barra de progresso no terminal

> Se quiser instalar manualmente uma por uma:
> ```powershell
> pip install pdfplumber pandas openpyxl tqdm
> ```

---

### Passo 5: Colocar os PDFs na pasta

Coloque os arquivos PDF de Relatorio Mensal dentro da pasta `pdf/`.

---

### Passo 6: Rodar o programa

```powershell
python main.py
```

O programa vai mostrar uma barra de progresso e, ao final, um resumo:

```
  Relatorio_mensal.pdf: 100%|█████████████████████████| 111/111 [00:28<00:00]
    Opcoes de Compra: 1257 registros
    Opcoes de Venda: 418 registros

  1 PDF(s) processado(s) -> 1675 registros
  Excel: excels/Relatorio_mensal.xlsx
  Tempo: 28s
```

O Excel gerado estara na pasta `excels/`.

---

### (Opcional) Salvar as bibliotecas no requirements.txt

Se voce instalar novas bibliotecas e quiser atualizar o `requirements.txt`:

```powershell
pip freeze > requirements.txt
```

---

## Dicas e observacoes

- **Sempre ative o venv** antes de rodar: `.\.venv\Scripts\activate`
- O programa processa **qualquer PDF** que esteja na pasta `pdf/`
- Os valores no Excel sao salvos como **texto** para preservar a formatacao original (ex: `65.000` nao vira `65`)
- Se o PDF tiver paginas que nao sao de operacoes de opcoes, elas sao ignoradas automaticamente
- O programa usa regex (expressao regular) para extrair os dados — se o PDF for digitalizado (escaneado/OCR), pode haver perda de dados

