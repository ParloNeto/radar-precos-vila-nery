"""Radar de Preços da Vila Nery: bot do Telegram."""
import asyncio
import hashlib
import logging
from datetime import datetime, timezone
from html import escape
from itertools import groupby

from telegram import BotCommand, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import BadRequest
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

import banco
import config

log = logging.getLogger("radar")

MAX_PRODUTOS = 5
MAX_LOJAS = 3

AVISO = (
    "<b>Antes de começar, um aviso sobre os seus dados</b>\n\n"
    "Este bot faz parte de um trabalho de faculdade de {responsavel}, na Uninter.\n\n"
    "<b>Se você concordar, eu guardo:</b>\n"
    "• seu nome no Telegram{nome}\n"
    "• seu número de identificação no Telegram (não é o telefone)\n"
    "• o dia e a hora em que você usou o bot\n\n"
    "<b>Para quê:</b> mostrar à faculdade que o bot foi usado por moradores. "
    "Seu nome e os horários podem aparecer em imagens no trabalho entregue.\n\n"
    "<b>Até quando:</b> {exclusao}. Para apagar antes, mande /apagar. "
    "O que já tiver sido entregue à faculdade não sai por esse comando; "
    "nesse caso, fale com {responsavel}: {contato}.\n\n"
    "Eu <b>não guardo</b> o que você pesquisa.\n\n"
    "<b>Você escolhe.</b> O bot funciona igual se você não concordar. "
    "Se você tem menos de 18 anos, toque em “Usar sem registro”."
)

COMO_USAR = (
    "Escreva o nome de um produto e eu mostro onde está mais barato.\n\n"
    "Por exemplo: <b>arroz</b>"
)


def texto_do_aviso(cfg: config.Config, nome: str = "") -> str:
    return AVISO.format(
        responsavel=escape(cfg.responsavel_nome),
        contato=escape(cfg.responsavel_contato),
        exclusao=cfg.data_exclusao.strftime("%d/%m/%Y"),
        nome=f": <b>{escape(nome)}</b>" if nome else "",
    )


def versao_do_aviso(cfg: config.Config) -> str:
    """Muda quando o aviso muda; assim o bot pede o consentimento de novo."""
    return hashlib.sha256(texto_do_aviso(cfg).encode()).hexdigest()[:12]


def reais(valor) -> str:
    return "R$ " + f"{valor:,.2f}".translate(str.maketrans(",.", ".,"))


def montar_resposta(linhas: list[tuple]) -> str:
    if not linhas:
        return (
            "Não encontrei preço recente para esse produto.\n\n"
            "Confira se o nome está certo ou tente uma palavra só, "
            "como <b>arroz</b> ou <b>leite</b>."
        )
    grupos = [(nome, list(g)) for nome, g in groupby(linhas, key=lambda linha: linha[0])]
    partes = []
    for produto, precos in grupos[:MAX_PRODUTOS]:
        texto = [f"🛒 <b>{escape(produto)}</b>"]
        for i, (_, loja, preco, data) in enumerate(precos[:MAX_LOJAS]):
            # Mais de uma loja pode ter o menor preço.
            marca = "✅ " if preco == precos[0][2] else ""
            texto.append(f"{marca}{reais(preco)} em {escape(loja)} (visto em {data:%d/%m})")
        partes.append("\n".join(texto))
    if len(grupos) > MAX_PRODUTOS:
        partes.append(
            f"Achei {len(grupos)} produtos e mostrei {MAX_PRODUTOS}. "
            "Escreva o nome mais completo para ver o que falta."
        )
    partes.append("✅ é o menor preço que encontrei. O preço pode ter mudado na loja.")
    return "\n\n".join(partes)


def _cfg(context) -> config.Config:
    return context.bot_data["config"]


async def _responder(update: Update, texto: str, teclado=None):
    await update.effective_chat.send_message(texto, parse_mode="HTML", reply_markup=teclado)


async def _mostrar_aviso(update: Update, cfg):
    versao = versao_do_aviso(cfg)
    teclado = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("✅ Concordo", callback_data=f"sim:{versao}")],
            [InlineKeyboardButton("Usar sem registro", callback_data=f"nao:{versao}")],
        ]
    )
    await _responder(update, texto_do_aviso(cfg, update.effective_user.full_name), teclado)


async def _consentiu(update: Update, cfg) -> bool:
    return await asyncio.to_thread(
        banco.tem_consentimento, update.effective_user.id, versao_do_aviso(cfg)
    )


async def _registrar(update: Update, cfg, tipo: str, quando):
    if await asyncio.to_thread(banco.hoje) > cfg.data_exclusao:
        return  # o prazo prometido no aviso acabou
    await asyncio.to_thread(
        banco.registrar_acesso, update.effective_user.id, versao_do_aviso(cfg), tipo, quando
    )


async def _pesquisar(update: Update, cfg, texto: str):
    linhas = await asyncio.to_thread(banco.buscar_precos, texto, cfg.validade_dias)
    await _responder(update, montar_resposta(linhas))


async def iniciar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cfg = _cfg(context)
    await _responder(update, "Olá! Sou o Radar de Preços da Vila Nery. 🛒")
    if await _consentiu(update, cfg):
        await _registrar(update, cfg, "entrada", update.message.date)
        await _responder(update, COMO_USAR)
    else:
        context.user_data.clear()
        await _mostrar_aviso(update, cfg)


async def receber_mensagem(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cfg = _cfg(context)
    texto = update.message.text[:100]
    if await _consentiu(update, cfg):
        await _registrar(update, cfg, "consulta", update.message.date)
    elif not context.user_data.get("sem_registro"):
        # Guarda a busca só na memória, para responder logo depois da escolha.
        context.user_data["busca_pendente"] = texto
        await _mostrar_aviso(update, cfg)
        return
    await _pesquisar(update, cfg, texto)


async def escolher_registro(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cfg = _cfg(context)
    query = update.callback_query
    await query.answer()
    await _tirar_botoes(query)
    escolha, versao = query.data.split(":")
    if versao != versao_do_aviso(cfg):
        await _responder(update, "O aviso mudou. Por favor, leia de novo e escolha.")
        await _mostrar_aviso(update, cfg)
        return

    pendente = context.user_data.pop("busca_pendente", None)
    if escolha == "sim":
        if not await _consentiu(update, cfg):
            usuario = update.effective_user
            await asyncio.to_thread(
                banco.salvar_consentimento, usuario.id, usuario.full_name, versao
            )
            agora = datetime.now(timezone.utc)
            await _registrar(update, cfg, "consulta" if pendente else "entrada", agora)
        context.user_data.pop("sem_registro", None)
        await _responder(update, "Obrigado! Seu uso será registrado. Para apagar, mande /apagar.")
    else:
        # Quem tinha concordado antes e agora recusa tem os dados apagados.
        await asyncio.to_thread(banco.apagar_usuario, update.effective_user.id)
        context.user_data["sem_registro"] = True
        await _responder(update, "Tudo bem! Nada sobre você será registrado.")

    if pendente:
        await _pesquisar(update, cfg, pendente)
    else:
        await _responder(update, COMO_USAR)


async def privacidade(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cfg = _cfg(context)
    if await _consentiu(update, cfg):
        await _responder(update, texto_do_aviso(cfg))
        await _responder(update, "Hoje você está <b>com registro</b>. Para apagar, mande /apagar.")
    else:
        await _mostrar_aviso(update, cfg)


async def apagar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    teclado = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("Sim, apagar", callback_data="apagar")],
            [InlineKeyboardButton("Não, manter", callback_data="manter")],
        ]
    )
    await _responder(update, "Quer apagar seu nome e seus horários de uso?", teclado)


async def confirmar_apagar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await _tirar_botoes(query)
    if query.data == "manter":
        await _responder(update, "Certo, nada foi apagado.")
        return
    apagou = await asyncio.to_thread(banco.apagar_usuario, update.effective_user.id)
    context.user_data.clear()
    context.user_data["sem_registro"] = True
    await _responder(
        update,
        ("Pronto, seus dados foram apagados." if apagou else "Não havia nada seu guardado.")
        + " Você pode continuar usando o bot sem registro.",
    )


async def ajuda(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _responder(
        update,
        COMO_USAR + "\n\n/privacidade: ver o aviso sobre os seus dados\n/apagar: apagar os seus dados",
    )


async def meu_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _responder(update, f"Seu número no Telegram é {update.effective_user.id}")


async def nao_entendi(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _responder(update, "Por enquanto só entendo texto escrito.\n\n" + COMO_USAR)


async def _tirar_botoes(query):
    try:
        await query.edit_message_reply_markup(None)
    except BadRequest:
        pass  # toque repetido: os botões já saíram


async def tratar_erro(update: object, context: ContextTypes.DEFAULT_TYPE):
    log.error("Erro ao atender uma mensagem", exc_info=context.error)
    if isinstance(update, Update) and update.effective_chat:
        await _responder(update, "Tive um problema agora. Por favor, tente de novo daqui a pouco.")


async def _publicar_menu(app: Application):
    await app.bot.set_my_commands(
        [
            BotCommand("start", "Começar"),
            BotCommand("ajuda", "Como usar"),
            BotCommand("privacidade", "O que é guardado sobre você"),
            BotCommand("apagar", "Apagar os seus dados"),
        ]
    )


def configurar(app: Application, cfg: config.Config):
    app.bot_data["config"] = cfg
    # Só conversas particulares: em grupo, o aviso não chegaria a cada pessoa.
    particular = filters.ChatType.PRIVATE & filters.UpdateType.MESSAGE
    for nome, funcao in (
        ("start", iniciar),
        ("ajuda", ajuda),
        ("privacidade", privacidade),
        ("apagar", apagar),
        ("meuid", meu_id),
    ):
        app.add_handler(CommandHandler(nome, funcao, filters=particular))
    app.add_handler(MessageHandler(particular & filters.TEXT & ~filters.COMMAND, receber_mensagem))
    app.add_handler(MessageHandler(particular, nao_entendi))
    app.add_handler(CallbackQueryHandler(escolher_registro, pattern=r"^(sim|nao):\w+$"))
    app.add_handler(CallbackQueryHandler(confirmar_apagar, pattern=r"^(apagar|manter)$"))
    app.add_error_handler(tratar_erro)


def main():
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
    # Em INFO, o httpx escreve o endereço completo, que contém o token.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        cfg = config.carregar()
    except config.ErroDeConfiguracao as erro:
        raise SystemExit(f"Configuração incompleta. {erro}")
    try:
        banco.criar_tabelas()
        hoje = banco.hoje()
    except banco.psycopg2.OperationalError as erro:
        raise SystemExit(f"Não consegui abrir o banco de dados. Confira o .env.\n{erro}")
    if hoje > cfg.data_exclusao:
        raise SystemExit(
            "O prazo de guarda (DATA_EXCLUSAO) já passou.\n"
            "Apague os registros com: python gerenciar.py apagar-registros\n"
            "Se o bot for continuar, coloque uma nova data no .env."
        )
    app = Application.builder().token(cfg.token).post_init(_publicar_menu).build()
    configurar(app, cfg)
    print("Bot rodando. Para parar, aperte Ctrl+C.")
    app.run_polling()


if __name__ == "__main__":
    main()
