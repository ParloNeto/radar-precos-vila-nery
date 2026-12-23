"""Tudo o que o bot lê e grava no PostgreSQL."""
import re
import unicodedata
from contextlib import contextmanager
from pathlib import Path

import psycopg2

from config import dados_do_banco

HOJE = "(now() AT TIME ZONE 'America/Sao_Paulo')::date"

# Palavras que as pessoas escrevem em volta do produto: "quanto custa o arroz?"
PALAVRAS_IGNORADAS = {
    "a", "o", "as", "os", "de", "do", "da", "dos", "das", "um", "uma", "no", "na",
    "em", "e", "qual", "quanto", "custa", "ta", "esta", "preco", "precos", "valor",
    "mais", "barato", "menor", "onde", "tem", "quero", "por", "favor",
}


@contextmanager
def conexao():
    con = psycopg2.connect(**dados_do_banco())
    try:
        with con, con.cursor() as cursor:
            yield cursor
    finally:
        con.close()


def criar_tabelas():
    with conexao() as c:
        c.execute((Path(__file__).parent / "schema.sql").read_text(encoding="utf-8"))


def hoje():
    """A data em São Carlos, mesmo que o computador esteja em outro fuso."""
    with conexao() as c:
        c.execute(f"SELECT {HOJE}")
        return c.fetchone()[0]


def normalizar(texto: str) -> str:
    """'  Açúcar  Cristal' vira 'acucar cristal'."""
    sem_acento = "".join(
        letra
        for letra in unicodedata.normalize("NFD", texto)
        if not unicodedata.combining(letra)
    )
    return " ".join(sem_acento.lower().split())


def _palavras(texto: str) -> list[str]:
    return re.findall(r"\w+", normalizar(texto))


def _escolher_produtos(texto: str, produtos: list[tuple]) -> list[int]:
    """Prefere a palavra inteira: 'sal' só acha 'salsicha' se não houver 'sal'."""
    busca = [p for p in _palavras(texto) if p not in PALAVRAS_IGNORADAS]
    if not busca:
        return []
    exatos, parecidos = [], []
    for id_, nome in produtos:
        palavras = _palavras(nome)
        if all(b in palavras for b in busca):
            exatos.append(id_)
        elif all(any(p.startswith(b) for p in palavras) for b in busca):
            parecidos.append(id_)
    return exatos or parecidos


def buscar_precos(texto: str, validade_dias: int) -> list[tuple]:
    """Devolve (produto, estabelecimento, preço, data), do mais barato ao mais caro
    em cada produto. Usa só o preço mais recente de cada loja, dentro da validade.
    """
    with conexao() as c:
        c.execute("SELECT id, nome FROM produtos")
        ids = _escolher_produtos(texto, c.fetchall())
        if not ids:
            return []
        c.execute(
            f"""
            SELECT produto, loja, preco, coletado_em FROM (
                SELECT DISTINCT ON (h.produto_id, h.estabelecimento_id)
                       p.nome AS produto, e.nome AS loja, h.preco, h.coletado_em
                FROM historico_precos h
                JOIN produtos p ON p.id = h.produto_id
                JOIN estabelecimentos e ON e.id = h.estabelecimento_id
                WHERE h.produto_id = ANY(%s)
                ORDER BY h.produto_id, h.estabelecimento_id, h.coletado_em DESC
            ) atuais
            WHERE coletado_em >= {HOJE} - %s
            ORDER BY produto, preco, loja
            """,
            (ids, validade_dias),
        )
        return c.fetchall()


def _id_por_nome(c, tabela: str, nome: str) -> int:
    c.execute(
        f"""INSERT INTO {tabela} (nome, chave) VALUES (%s, %s)
            ON CONFLICT (chave) DO UPDATE SET nome = {tabela}.nome RETURNING id""",
        (nome, normalizar(nome)),
    )
    return c.fetchone()[0]


def salvar_precos(linhas: list[tuple]):
    """Grava (produto, estabelecimento, preço, data). Ou entra tudo, ou nada."""
    with conexao() as c:
        for produto, loja, preco, data in linhas:
            c.execute(
                """INSERT INTO historico_precos VALUES (%s, %s, %s, %s)
                   ON CONFLICT (produto_id, estabelecimento_id, coletado_em)
                   DO UPDATE SET preco = EXCLUDED.preco""",
                (
                    _id_por_nome(c, "produtos", produto),
                    _id_por_nome(c, "estabelecimentos", loja),
                    preco,
                    data,
                ),
            )


def remover_precos_de(sufixo: str):
    """Apaga as lojas cujo nome termina com o sufixo, e os preços delas."""
    with conexao() as c:
        filtro = "(SELECT id FROM estabelecimentos WHERE right(nome, length(%s)) = %s)"
        c.execute(
            f"DELETE FROM historico_precos WHERE estabelecimento_id IN {filtro}", (sufixo, sufixo)
        )
        c.execute(f"DELETE FROM estabelecimentos WHERE id IN {filtro}", (sufixo, sufixo))


def tem_consentimento(telegram_id: int, aviso_versao: str) -> bool:
    with conexao() as c:
        c.execute(
            "SELECT 1 FROM usuarios WHERE telegram_id = %s AND aviso_versao = %s",
            (telegram_id, aviso_versao),
        )
        return c.fetchone() is not None


def salvar_consentimento(telegram_id: int, nome: str, aviso_versao: str):
    with conexao() as c:
        c.execute(
            """INSERT INTO usuarios (telegram_id, nome, aviso_versao) VALUES (%s, %s, %s)
               ON CONFLICT (telegram_id) DO UPDATE
               SET nome = EXCLUDED.nome, aviso_versao = EXCLUDED.aviso_versao,
                   consentiu_em = now()""",
            (telegram_id, nome, aviso_versao),
        )


def registrar_acesso(telegram_id: int, aviso_versao: str, tipo: str, quando):
    """O próprio INSERT exige o consentimento; sem ele, nada é gravado."""
    with conexao() as c:
        c.execute(
            """INSERT INTO acessos (telegram_id, tipo, acessado_em)
               SELECT telegram_id, %s, %s FROM usuarios
               WHERE telegram_id = %s AND aviso_versao = %s""",
            (tipo, quando, telegram_id, aviso_versao),
        )


def apagar_usuario(telegram_id: int) -> bool:
    with conexao() as c:
        c.execute("DELETE FROM usuarios WHERE telegram_id = %s", (telegram_id,))
        return c.rowcount > 0


def apagar_todos_os_registros() -> int:
    with conexao() as c:
        c.execute("DELETE FROM usuarios")
        return c.rowcount


def listar_acessos() -> list[tuple]:
    with conexao() as c:
        c.execute(
            """SELECT u.telegram_id, u.nome,
                      a.acessado_em AT TIME ZONE 'America/Sao_Paulo', a.tipo
               FROM acessos a JOIN usuarios u USING (telegram_id)
               ORDER BY a.acessado_em, a.id"""
        )
        return c.fetchall()
