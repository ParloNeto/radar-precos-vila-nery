"""Testes automáticos com nomes e preços FICTÍCIOS, num banco separado.

Nada daqui serve como evidência de uso. O banco precisa ter nome terminado em
"_teste", porque os testes apagam o conteúdo dele.
"""
import asyncio
import json
import os
import sys
from datetime import timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["DB_NAME"] = os.getenv("DB_NAME_TESTE", "radar_teste")
assert os.environ["DB_NAME"].endswith("_teste")

import banco  # noqa: E402
import bot  # noqa: E402
import config  # noqa: E402
import gerenciar  # noqa: E402
from telegram import Update  # noqa: E402
from telegram.ext import Application  # noqa: E402
from telegram.request import BaseRequest  # noqa: E402

HOJE = banco.hoje()
CFG = config.Config("1:ficticio", "Responsável Teste", "contato@example.com",
                    HOJE + timedelta(days=30), 15, frozenset())


class TelegramFalso(BaseRequest):
    """Fica no lugar da internet e anota o que o bot tentaria enviar."""

    read_timeout = 5

    def __init__(self):
        self.enviados = []

    async def initialize(self): ...

    async def shutdown(self): ...

    async def do_request(self, url, method, request_data=None, **_):
        metodo = url.rsplit("/", 1)[1]
        dados = request_data.parameters if request_data else {}
        self.enviados.append((metodo, dados))
        if metodo == "getMe":
            r = {"id": 1, "is_bot": True, "first_name": "Bot", "username": "teste_bot"}
        elif metodo in ("sendMessage", "editMessageReplyMarkup"):
            r = {"message_id": 1, "date": 0, "chat": {"id": 1, "type": "private"}, "text": "x"}
        else:
            r = True
        return 200, json.dumps({"ok": True, "result": r}).encode()


class Conversa:
    def __init__(self, cfg=CFG):
        self.cfg, self.rede, self.n = cfg, TelegramFalso(), 0
        self.app = Application.builder().token(cfg.token).request(self.rede).build()
        bot.configurar(self.app, cfg)

    async def _enviar(self, conteudo):
        self.n += 1
        inicio = len(self.rede.enviados)
        await self.app.process_update(
            Update.de_json({"update_id": self.n, **conteudo}, self.app.bot))
        return [d for m, d in self.rede.enviados[inicio:] if m == "sendMessage"]

    async def escrever(self, texto, pessoa=10, tipo="private", chave="message", **extra):
        msg = {"message_id": self.n, "date": 1700000000, "text": texto,
               "chat": {"id": pessoa, "type": tipo},
               "from": {"id": pessoa, "is_bot": False, "first_name": "Fulana <Teste>"}, **extra}
        if texto.startswith("/"):
            msg["entities"] = [{"type": "bot_command", "offset": 0, "length": len(texto)}]
        return await self._enviar({chave: msg})

    async def tocar(self, dado, pessoa=10):
        return await self._enviar({"callback_query": {
            "id": "1", "chat_instance": "1", "data": dado,
            "from": {"id": pessoa, "is_bot": False, "first_name": "Fulana <Teste>"},
            "message": {"message_id": 1, "date": 1700000000, "text": "x",
                        "chat": {"id": pessoa, "type": "private"}}}})

    async def concordar(self, pessoa=10):
        return await self.tocar("sim:" + bot.versao_do_aviso(self.cfg), pessoa)

    async def recusar(self, pessoa=10):
        return await self.tocar("nao:" + bot.versao_do_aviso(self.cfg), pessoa)


def conversar(roteiro, cfg=CFG):
    async def rodar():
        c = Conversa(cfg)
        async with c.app:
            await roteiro(c)
    asyncio.run(rodar())


def contar(tabela):
    with banco.conexao() as c:
        c.execute(f"SELECT count(*) FROM {tabela}")
        return c.fetchone()[0]


@pytest.fixture(autouse=True)
def banco_limpo():
    banco.criar_tabelas()
    with banco.conexao() as c:
        c.execute("TRUNCATE usuarios, acessos, historico_precos, produtos, "
                  "estabelecimentos RESTART IDENTITY")
    banco.salvar_precos([
        ("Arroz Fictício 5kg", "Loja A", 30, HOJE),
        ("Arroz Fictício 5kg", "Loja B", 25, HOJE),
        ("Açúcar Fictício 1kg", "Loja A", 5, HOJE),
        ("Sal Fictício 1kg", "Loja A", 3, HOJE),
        ("Salsicha Fictícia", "Loja A", 12, HOJE),
    ])


def test_nada_e_gravado_antes_da_escolha():
    async def r(c):
        respostas = await c.escrever("/start")
        aviso = respostas[-1]["text"]
        assert "Fulana &lt;Teste&gt;" in aviso
        assert "Responsável Teste" in aviso and "contato@example.com" in aviso
        assert "/apagar" in aviso
        await c.escrever("arroz")
        assert contar("usuarios") == contar("acessos") == 0
    conversar(r)


def test_quem_concorda_e_registrado_com_nome_data_e_hora():
    async def r(c):
        await c.escrever("/start")
        await c.concordar()
        await c.escrever("arroz")
        linhas = banco.listar_acessos()
        assert [(x[0], x[1], x[3]) for x in linhas] == [
            (10, "Fulana <Teste>", "consulta"), (10, "Fulana <Teste>", "entrada")]
        # 1700000000 é 14/11/2023 às 19h13min20s em São Paulo
        assert linhas[0][2].strftime("%d/%m/%Y %H:%M:%S") == "14/11/2023 19:13:20"
    conversar(r)


def test_quem_recusa_usa_o_bot_e_nao_e_registrado():
    async def r(c):
        await c.escrever("/start")
        await c.recusar()
        respostas = await c.escrever("arroz")
        assert "R$ 25,00 em Loja B" in respostas[0]["text"]
        assert contar("usuarios") == contar("acessos") == 0
    conversar(r)


def test_busca_feita_antes_da_escolha_e_respondida_depois():
    async def r(c):
        await c.escrever("arroz")
        assert "Loja B" in (await c.concordar())[-1]["text"]
        assert contar("acessos") == 1
    conversar(r)


def test_toque_repetido_nao_duplica_acesso():
    async def r(c):
        await c.concordar()
        await c.concordar()
        assert contar("acessos") == 1
    conversar(r)


def test_apagar_pede_confirmacao_e_so_apaga_a_propria_pessoa():
    async def r(c):
        await c.concordar(10)
        await c.concordar(20)
        await c.escrever("/apagar", 10)
        await c.tocar("manter", 10)
        assert contar("usuarios") == 2
        await c.tocar("apagar", 10)
        assert {x[0] for x in banco.listar_acessos()} == {20}
        await c.escrever("arroz", 10)
        assert contar("acessos") == 1
    conversar(r)


def test_aviso_alterado_pede_consentimento_de_novo():
    async def primeiro(c):
        await c.concordar()
    conversar(primeiro)
    novo = config.Config("1:ficticio", "Outra Pessoa", "x", CFG.data_exclusao, 15, frozenset())

    async def segundo(c):
        assert "Outra Pessoa" in (await c.escrever("arroz"))[-1]["text"]
        assert contar("acessos") == 1
        await c.tocar("sim:" + bot.versao_do_aviso(CFG))  # botão do aviso velho
        assert contar("acessos") == 1
    conversar(segundo, novo)


def test_depois_do_prazo_nao_registra():
    vencido = config.Config("1:ficticio", "R", "x", HOJE - timedelta(days=1), 15, frozenset())

    async def r(c):
        await c.concordar()
        await c.escrever("arroz")
        assert contar("acessos") == 0
    conversar(r, vencido)


def test_ignora_grupo_e_mensagem_editada():
    async def r(c):
        assert await c.escrever("arroz", tipo="group") == []
        assert await c.escrever("arroz", chave="edited_message") == []
    conversar(r)


def test_falha_no_banco_vira_mensagem_amigavel(monkeypatch):
    def falhar(*_):
        raise RuntimeError("falha simulada")
    monkeypatch.setattr(banco, "tem_consentimento", falhar)

    async def r(c):
        texto = (await c.escrever("arroz"))[0]["text"]
        assert "tente de novo" in texto and "simulada" not in texto
    conversar(r)


@pytest.mark.parametrize("texto,esperado", [
    ("ACUCAR", {"Açúcar Fictício 1kg"}),
    ("Quanto custa o arroz?", {"Arroz Fictício 5kg"}),
    ("sal", {"Sal Fictício 1kg"}),
    ("salsi", {"Salsicha Fictícia"}),
    ("%", set()), ("' OR 1=1 --", set()), ("de", set()), ("caviar", set()),
])
def test_busca(texto, esperado):
    assert {x[0] for x in banco.buscar_precos(texto, 15)} == esperado


def test_usa_o_preco_mais_recente_da_loja_e_ignora_o_vencido():
    banco.salvar_precos([("Café Fictício", "Loja A", 10, HOJE - timedelta(days=5)),
                         ("Café Fictício", "Loja A", 20, HOJE),
                         ("Café Fictício", "Loja B", 1, HOJE - timedelta(days=16))])
    assert [(x[1], x[2]) for x in banco.buscar_precos("cafe", 15)] == [("Loja A", 20)]


def test_resposta_tem_preco_brasileiro_empate_e_limite():
    linhas = [("Produto <1>", loja, 1234.5, HOJE) for loja in ("A", "B")]
    texto = bot.montar_resposta(linhas)
    assert texto.count("✅ R$ 1.234,50") == 2 and "&lt;1&gt;" in texto
    muitos = [(f"P{i}", "A", 1, HOJE) for i in range(7)]
    assert "Achei 7 produtos" in bot.montar_resposta(muitos)


@pytest.mark.parametrize("codificacao", ["utf-8-sig", "cp1252"])
def test_importa_csv_do_excel(tmp_path, codificacao):
    arq = tmp_path / "p.csv"
    arq.write_bytes(f"Produto;Estabelecimento;Preço;Data\r\nFeijão;Loja Ç;R$ 1.008,90;{HOJE:%d/%m/%Y}\r\n;;;\r\n"
                    .encode(codificacao))
    gerenciar.main(["importar-precos", str(arq)])
    linha = banco.buscar_precos("feijao", 15)[0]
    assert linha[1] == "Loja Ç" and float(linha[2]) == 1008.90


def test_csv_com_erro_nao_grava_nada(tmp_path):
    antes = contar("produtos")
    arq = tmp_path / "p.csv"
    arq.write_text(f"produto;estabelecimento;preco;data\nBom;L;1,00;{HOJE:%d/%m/%Y}\n"
                   f"Ruim;L;abc;{HOJE:%d/%m/%Y}\nRuim;L;1,00;2024-01-01\nRuim;L;1,00;01/01/2999\n",
                   encoding="utf-8")
    with pytest.raises(SystemExit) as erro:
        gerenciar.main(["importar-precos", str(arq)])
    assert all(f"Linha {n}" in str(erro.value) for n in (3, 4, 5))
    assert contar("produtos") == antes


def test_relatorio_separa_testes(monkeypatch, capsys):
    monkeypatch.setenv("IDS_DE_TESTE", "20")

    async def r(c):
        await c.concordar(10)
        await c.concordar(20)
    conversar(r)
    gerenciar.main(["acessos"])
    saida = capsys.readouterr().out
    assert saida.count("(TESTE)") == 1
    assert "1 pessoa(s), 1 acesso(s)" in saida


def test_apagar_registros_exige_confirmacao(monkeypatch):
    banco.salvar_consentimento(10, "Fulana", "v")
    monkeypatch.setattr("builtins.input", lambda _: "sim")
    gerenciar.main(["apagar-registros"])
    assert contar("usuarios") == 1
    monkeypatch.setattr("builtins.input", lambda _: "APAGAR")
    gerenciar.main(["apagar-registros"])
    assert contar("usuarios") == 0 and contar("produtos") > 0


def test_demonstracao_e_sempre_identificada_e_pode_ser_removida():
    antes = contar("historico_precos")
    gerenciar.main(["carregar-demonstracao"])
    gerenciar.main(["carregar-demonstracao"])
    for produto in gerenciar.DEMONSTRACAO:
        linhas = [x for x in banco.buscar_precos(produto, 15) if x[0] == produto]
        assert linhas and all(x[1].endswith("(fictício)") for x in linhas)
    assert contar("usuarios") == contar("acessos") == 0
    gerenciar.main(["remover-demonstracao"])
    assert contar("historico_precos") == antes
