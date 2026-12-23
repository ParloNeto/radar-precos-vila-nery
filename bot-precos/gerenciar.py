"""Tarefas de quem cuida do bot. Uso:

python gerenciar.py importar-precos precos.csv
python gerenciar.py carregar-demonstracao
python gerenciar.py remover-demonstracao
python gerenciar.py acessos
python gerenciar.py apagar-registros
"""
import argparse
import csv
import io
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

import banco
import config

COLUNAS = ["produto", "estabelecimento", "preco", "data"]

# Preços inventados para o vídeo. O nome da loja aparece em toda resposta do bot,
# então quem assiste sempre vê que o dado é fictício.
FICTICIO = "(fictício)"
DEMONSTRACAO = {
    "Arroz branco 5kg": ("27.90", "25.50", None),
    "Feijão carioca 1kg": ("7.90", "8.40", None),
    "Leite integral 1L": ("5.20", "4.90", None),
    "Açúcar cristal 1kg": ("4.30", "4.30", None),
    "Café torrado 500g": ("18.90", "17.50", None),
    "Dipirona 500mg": (None, None, "6.50"),
}
LOJAS_DEMONSTRACAO = ("Mercado A", "Mercado B", "Farmácia C")


def _ler_preco(texto: str) -> Decimal:
    limpo = texto.replace("R$", "").strip()
    if "," in limpo:
        limpo = limpo.replace(".", "").replace(",", ".")
    valor = Decimal(limpo)
    if not valor.is_finite() or valor <= 0 or valor != round(valor, 2):
        raise InvalidOperation
    return valor


def ler_precos(caminho: str) -> list[tuple]:
    conteudo = Path(caminho).read_bytes()
    try:
        texto = conteudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = conteudo.decode("cp1252")  # formato comum do Excel em português
    primeira = texto.split("\n", 1)[0]
    leitor = csv.DictReader(io.StringIO(texto), delimiter=";" if ";" in primeira else ",")
    colunas = [banco.normalizar(c) for c in leitor.fieldnames or []]
    if colunas != COLUNAS:
        raise ValueError("A primeira linha do arquivo deve ser: " + ";".join(COLUNAS))
    leitor.fieldnames = colunas

    hoje = banco.hoje()
    linhas, erros = [], []
    for linha in leitor:
        n = leitor.line_num
        campos = [(linha[c] or "").strip() for c in COLUNAS]
        if not any(campos):
            continue
        produto, loja, preco, data = campos
        if not produto or not loja or None in linha:
            erros.append(f"Linha {n}: confira se há produto, estabelecimento, preço e data.")
            continue
        try:
            valor = _ler_preco(preco)
        except InvalidOperation:
            erros.append(f"Linha {n}: preço inválido ({preco or 'vazio'}). Use 5,90.")
            continue
        try:
            dia = datetime.strptime(data, "%d/%m/%Y").date()
        except ValueError:
            erros.append(f"Linha {n}: data inválida ({data or 'vazia'}). Use dia/mês/ano.")
            continue
        if dia > hoje:
            erros.append(f"Linha {n}: a data {data} está no futuro.")
            continue
        linhas.append((produto, loja, valor, dia))
    if erros:
        raise ValueError("Nada foi gravado. Corrija:\n" + "\n".join(erros))
    if not linhas:
        raise ValueError("O arquivo não tem nenhum preço.")
    return linhas


def importar(caminho: str):
    linhas = ler_precos(caminho)
    banco.criar_tabelas()
    banco.salvar_precos(linhas)
    print(f"{len(linhas)} preços gravados.")


def carregar_demonstracao():
    banco.criar_tabelas()
    hoje = banco.hoje()
    banco.salvar_precos(
        [
            (produto, f"{loja} {FICTICIO}", Decimal(preco), hoje)
            for produto, precos in DEMONSTRACAO.items()
            for loja, preco in zip(LOJAS_DEMONSTRACAO, precos)
            if preco
        ]
    )
    print("Preços fictícios gravados com a data de hoje. Pesquise, por exemplo: arroz")


def mostrar_acessos():
    testes = config.ids_de_teste()
    linhas = banco.listar_acessos()
    print("Radar de Preços Vila Nery: acessos com consentimento")
    print(f"{'NOME':<30} {'DATA':<10} {'HORA':<8} {'TIPO':<8}")
    for id_, nome, quando, tipo in linhas:
        marca = " (TESTE)" if id_ in testes else ""
        print(f"{nome[:30]:<30} {quando:%d/%m/%Y} {quando:%H:%M:%S} {tipo:<8}{marca}")
    reais = [linha for linha in linhas if linha[0] not in testes]
    print(
        f"\nSem contar testes: {len({linha[0] for linha in reais})} pessoa(s), "
        f"{len(reais)} acesso(s)."
    )


def apagar_registros():
    print("Isto apaga nomes e acessos de todos os moradores e não pode ser desfeito.")
    print("Os preços continuam no banco.")
    if input("Digite APAGAR para confirmar: ").strip() != "APAGAR":
        print("Nada foi apagado.")
        return
    print(f"{banco.apagar_todos_os_registros()} pessoa(s) apagada(s).")


def main(argumentos=None):
    parser = argparse.ArgumentParser(description="Tarefas do Radar de Preços")
    comandos = parser.add_subparsers(dest="comando", required=True)
    comandos.add_parser("importar-precos", help="grava os preços de um arquivo CSV").add_argument(
        "arquivo"
    )
    comandos.add_parser("carregar-demonstracao", help="grava preços fictícios para o vídeo")
    comandos.add_parser("remover-demonstracao", help="tira os preços fictícios")
    comandos.add_parser("acessos", help="mostra quem acessou, com data e hora")
    comandos.add_parser("apagar-registros", help="apaga nomes e acessos de todos")
    args = parser.parse_args(argumentos)
    try:
        if args.comando == "importar-precos":
            importar(args.arquivo)
        elif args.comando == "carregar-demonstracao":
            carregar_demonstracao()
        elif args.comando == "remover-demonstracao":
            banco.criar_tabelas()
            banco.remover_precos_de(FICTICIO)
            print("Preços fictícios removidos.")
        elif args.comando == "acessos":
            banco.criar_tabelas()
            mostrar_acessos()
        else:
            apagar_registros()
    except (ValueError, FileNotFoundError, config.ErroDeConfiguracao) as erro:
        raise SystemExit(str(erro))
    except banco.psycopg2.OperationalError as erro:
        raise SystemExit(f"Não consegui abrir o banco de dados. Confira o .env.\n{erro}")


if __name__ == "__main__":
    main()
