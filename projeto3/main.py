import time
from pathlib import Path

from etapa1 import executar as etapa1
from etapa2 import executar as etapa2
from etapa3 import executar as etapa3
from etapa4 import executar as etapa4
from etapa5 import executar as etapa5
from etapa6 import executar as etapa6

PASTA_EXCELS = Path("excels")
PASTA_SAIDA = Path("saida")


def formatar_tempo(segundos: float) -> str:
    minutos = int(segundos // 60)
    seg = int(segundos % 60)
    return f"{minutos}min {seg:02d}s" if minutos > 0 else f"{seg}s"


def main() -> None:
    inicio = time.perf_counter()

    print("=" * 55)
    print("  DE-PARA: BOLETAS x NOTAS DE CORRETAGEM")
    print("=" * 55)

    PASTA_SAIDA.mkdir(parents=True, exist_ok=True)

    # --- Etapa 1: Preparacao dos dados ---
    print("\n[Etapa 1] Preparacao dos dados")
    _livro1, _livro2 = etapa1()

    # --- Etapa 2: Filtragem por data e ticker ---
    print("\n[Etapa 2] Filtragem por data e ticker")
    _candidatos, _sem_candidatos = etapa2(_livro1, _livro2)

    # --- Etapa 3: Logica de estoque ---
    print("\n[Etapa 3] Logica de estoque (consumo sequencial)")
    _matches, _resumo, _livro1_final = etapa3(_candidatos, _livro1, _livro2)

    # --- Etapa 4: Validacao com tolerancia ---
    print("\n[Etapa 4] Validacao com tolerancia")
    _resumo_tol = etapa4(_resumo)

    # --- Etapa 5: Geracao do De-Para ---
    print("\n[Etapa 5] Geracao do De-Para")
    _depara = etapa5(_matches, _resumo_tol)

    # --- Etapa 6: Relatorio de residuos ---
    print("\n[Etapa 6] Relatorio de residuos")
    etapa6(_livro1_final, _resumo_tol)

    tempo = formatar_tempo(time.perf_counter() - inicio)
    print(f"\n{'=' * 55}")
    print(f"  Concluido em {tempo}")
    print(f"{'=' * 55}")


if __name__ == "__main__":
    main()
