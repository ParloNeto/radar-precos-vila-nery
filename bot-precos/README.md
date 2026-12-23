# Radar de Preços da Vila Nery

Bot do Telegram para consultar onde um produto básico está mais barato no bairro Vila Nery, em São Carlos (SP). A pessoa escreve o nome do produto, e o bot mostra os menores preços cadastrados, a loja e a data em que cada preço foi visto.

A conversa por mensagem foi escolhida para facilitar o uso por quem tem pouca familiaridade com tecnologia, em especial a população idosa. O projeto se relaciona ao ODS 10, Redução das Desigualdades.

## O que o bot faz

- Entende buscas sem acento e frases como "quanto custa o arroz?".
- Mostra até três lojas por produto, da mais barata para a mais cara.
- Considera o preço mais recente de cada loja e ignora os que passaram da validade (15 dias, por padrão).
- Pede consentimento antes de registrar qualquer acesso.

Feito com Python, [python-telegram-bot](https://docs.python-telegram-bot.org/) e PostgreSQL.

## Como instalar

Você precisa de Python 3.10 ou mais novo, PostgreSQL e uma conta no Telegram.

Os comandos são para o PowerShell, no Windows, dentro da pasta `bot-precos`. No Linux ou Mac, use `python3 -m venv .venv` para criar o ambiente e troque `.venv\Scripts\python` por `.venv/bin/python`.

1. Instale as dependências:

   ```
   py -m venv .venv
   .venv\Scripts\python -m pip install -r requirements.txt
   ```

2. Crie no PostgreSQL um banco vazio chamado `radar_vila_nery_v2`. As tabelas são criadas pelo programa.

3. No Telegram, mande `/newbot` ao [@BotFather](https://t.me/BotFather) e guarde o token que ele entrega.

4. Copie o arquivo de configuração e preencha a cópia:

   ```
   copy .env.exemplo .env
   notepad .env
   ```

   | Campo | O que colocar |
   | --- | --- |
   | `TELEGRAM_TOKEN` | Token entregue pelo @BotFather |
   | `DB_PORT` | Porta do PostgreSQL. O exemplo usa 5433; a instalação padrão usa 5432 |
   | `DB_USER` e `DB_PASSWORD` | Usuário e senha do PostgreSQL |
   | `RESPONSAVEL_NOME` e `RESPONSAVEL_CONTATO` | Aparecem no aviso de privacidade |
   | `DATA_EXCLUSAO` | Até quando os registros são guardados (dia/mês/ano, no futuro) |

   O `.env` contém senhas e não deve ser publicado.

## Como testar

Carregue os preços de demonstração e ligue o bot:

```
.venv\Scripts\python gerenciar.py carregar-demonstracao
.venv\Scripts\python bot.py
```

No Telegram, abra o bot, mande `/start`, escolha uma opção no aviso e pesquise `arroz` ou `dipirona`.

**Os preços e as lojas da demonstração são fictícios.** As lojas aparecem identificadas, como "Mercado A (fictício)". Para removê-las, use `gerenciar.py remover-demonstracao`.

### Comandos no Telegram

| Comando | Função |
| --- | --- |
| `/start` | Começar |
| `/ajuda` | Ver como usar |
| `/privacidade` | Ver o aviso sobre os dados |
| `/apagar` | Apagar os próprios dados |
| `/meuid` | Ver o próprio número no Telegram |

### Testes automáticos

Crie um banco vazio chamado `radar_teste` e rode:

```
.venv\Scripts\python -m pip install pytest
.venv\Scripts\python -m pytest
```

Os testes usam nomes e preços fictícios e simulam o Telegram, sem acessar a internet.

## Como cadastrar preços

Copie `precos_modelo.csv` com o nome `precos.csv` e preencha uma linha por preço. Exemplo com dados fictícios:

```
produto;estabelecimento;preco;data
Arroz Exemplo 5kg;Mercado Exemplo;25,90;05/03/2026
```

Depois, importe:

```
.venv\Scripts\python gerenciar.py importar-precos precos.csv
```

Se alguma linha tiver erro, o programa indica qual é e não grava nada.

## Dados pessoais e consentimento

Na primeira conversa, o bot explica o que guarda, para quê e até quando. A pessoa escolhe entre "Concordo" e "Usar sem registro", e o bot funciona igual nos dois casos.

De quem concorda, são guardados o nome e o número de identificação no Telegram, a data e a hora do consentimento e de cada acesso. **O produto pesquisado não é guardado**, porque uma busca por remédio pode revelar algo sobre a saúde da pessoa.

Cada pessoa pode apagar os próprios dados com `/apagar`. Para quem administra o bot:

- `gerenciar.py acessos` lista os acessos com consentimento. Os números colocados em `IDS_DE_TESTE`, no `.env`, aparecem marcados como TESTE.
- `gerenciar.py apagar-registros` apaga os registros de todos.

## Limitações

- O bot roda no computador local e só responde enquanto o programa está aberto.
- Os preços são cadastrados manualmente. Não há coleta automática em sites de lojas.
- Depois de `DATA_EXCLUSAO`, o bot para de registrar, mas os registros antigos precisam ser apagados com o comando acima.
- O preço pode ter mudado na loja desde a data mostrada.

## Arquivos

| Arquivo | Conteúdo |
| --- | --- |
| `bot.py` | Conversa no Telegram |
| `banco.py` e `schema.sql` | Consultas e tabelas do PostgreSQL |
| `gerenciar.py` | Importação de preços, demonstração e registros |
| `config.py` | Leitura do `.env` |
| `tests/` | Testes automáticos |
