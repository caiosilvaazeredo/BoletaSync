"""Adiciona o diretorio do projeto ao sys.path para que testes importem etapa1..7."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
