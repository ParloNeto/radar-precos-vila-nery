"""Lê as configurações do arquivo .env e avisa, em português, o que falta."""
import os
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from dotenv import load_dotenv

PASTA = Path(__file__).resolve().parent


class ErroDeConfiguracao(Exception):
    pass


@dataclass(frozen=True)
class Config:
    token: str
    responsavel_nome: str
    responsavel_contato: str
    data_exclusao: date
    validade_dias: int
    ids_de_teste: frozenset[int]


def dados_do_banco() -> dict:
    load_dotenv(PASTA / ".env")
    return {
        "host": os.getenv("DB_HOST", "localhost"),
        "port": os.getenv("DB_PORT", "5433"),
        "dbname": os.getenv("DB_NAME", "radar_vila_nery_v2"),
        "user": os.getenv("DB_USER", "postgres"),
        "password": os.getenv("DB_PASSWORD", ""),
        "connect_timeout": 5,
        "client_encoding": "UTF8",
    }


def ids_de_teste() -> frozenset[int]:
    load_dotenv(PASTA / ".env")
    partes = os.getenv("IDS_DE_TESTE", "").split(",")
    try:
        return frozenset(int(p) for p in partes if p.strip())
    except ValueError:
        raise ErroDeConfiguracao(
            "IDS_DE_TESTE deve ter só números separados por vírgula."
        ) from None


def carregar() -> Config:
    load_dotenv(PASTA / ".env")
    obrigatorios = (
        "TELEGRAM_TOKEN",
        "RESPONSAVEL_NOME",
        "RESPONSAVEL_CONTATO",
        "DATA_EXCLUSAO",
    )
    faltando = [n for n in obrigatorios if not os.getenv(n, "").strip()]
    if faltando:
        raise ErroDeConfiguracao("Preencha no arquivo .env: " + ", ".join(faltando))
    try:
        exclusao = datetime.strptime(os.environ["DATA_EXCLUSAO"].strip(), "%d/%m/%Y").date()
    except ValueError:
        raise ErroDeConfiguracao(
            "DATA_EXCLUSAO deve ser dia/mês/ano, por exemplo 31/01/2030."
        ) from None
    try:
        validade = int(os.getenv("VALIDADE_PRECO_DIAS") or "15")
    except ValueError:
        validade = 0
    if validade < 1:
        raise ErroDeConfiguracao("VALIDADE_PRECO_DIAS deve ser um número maior que zero.")
    return Config(
        token=os.environ["TELEGRAM_TOKEN"].strip(),
        responsavel_nome=os.environ["RESPONSAVEL_NOME"].strip(),
        responsavel_contato=os.environ["RESPONSAVEL_CONTATO"].strip(),
        data_exclusao=exclusao,
        validade_dias=validade,
        ids_de_teste=ids_de_teste(),
    )
