# Radar de Preços da Vila Nery: como colocar no ar

O bot responde no Telegram onde um produto está mais barato. Ele funciona enquanto o seu computador estiver ligado, com internet e com o programa aberto.

Os comandos abaixo são para Windows, no PowerShell, dentro desta pasta. No Linux ou Mac, troque `.venv\Scripts\python` por `.venv/bin/python`.

## Caminho curto para a entrega

1. Faça os passos 1 a 5 abaixo.
2. No lugar do passo 6, carregue preços fictícios: `.venv\Scripts\python gerenciar.py carregar-demonstracao`. As lojas aparecem como "Mercado A (fictício)" em toda resposta.
3. Ligue o bot (passo 7), mande `/start` do seu celular e grave o vídeo pesquisando "arroz" e "dipirona". Diga no vídeo que os preços são fictícios.
4. Coloque o seu número em `IDS_DE_TESTE`, para os seus acessos aparecerem como TESTE.

Isso demonstra o funcionamento. Não comprova o uso pela comunidade, que o roteiro pede à parte (seção 1).

Antes de pessoas de verdade usarem o bot, tire os preços fictícios com `gerenciar.py remover-demonstracao` e faça o passo 6 com alguns preços que você viu nas lojas.

## Primeira vez

**1. Instale** o Python 3.10 ou mais novo e o PostgreSQL. Na Atividade I você já usou os dois.

**2. Prepare o programa:**

```
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

**3. Crie um banco vazio** chamado `radar_vila_nery_v2` (no pgAdmin: botão direito em Databases, Create, Database). O bot cria as tabelas sozinho. O banco antigo, `radar_precos_vilanery`, não é usado nem alterado.

**4. Pegue o token** no Telegram, na conversa com o @BotFather. O token do bot atual está escrito no `prototipo-codigo.py`, então troque-o: mande `/revoke`, escolha o bot e use o token novo. Para criar outro, mande `/newbot`. O token é uma senha: não mande para ninguém e não coloque no GitHub.

**5. Preencha as configurações:**

```
copy .env.exemplo .env
notepad .env
```

- `DB_PASSWORD`: a senha do seu PostgreSQL. Confira também a porta em `DB_PORT` (na Atividade I era 5433).
- `RESPONSAVEL_NOME` e `RESPONSAVEL_CONTATO`: seu nome e um contato. Os moradores vão ver os dois.
- `DATA_EXCLUSAO`: até quando você guarda os nomes. Escolha uma data depois da correção do trabalho.

**6. Coloque os preços.** Copie `precos_modelo.csv` com o nome `precos.csv`, abra no Excel e preencha uma linha por preço que você viu na loja. Exemplo do formato, com dados fictícios:

```
produto;estabelecimento;preco;data
Arroz Exemplo 5kg;Mercado Exemplo;25,90;05/03/2030
```

Escreva o mesmo produto sempre do mesmo jeito, com a marca e o tamanho. Só assim o bot compara as lojas. Salve como CSV e rode:

```
.venv\Scripts\python gerenciar.py importar-precos precos.csv
```

Se houver erro, ele diz a linha e não grava nada.

**7. Ligue o bot:**

```
.venv\Scripts\python bot.py
```

Se aparecer erro de "Conflict", o bot está aberto em outro lugar. Feche a versão antiga.

## Antes de chamar os moradores

1. Mande `/start` ao bot e leia o aviso como se fosse um morador.
2. Mande `/meuid`, copie o número para `IDS_DE_TESTE` no `.env` e reinicie o bot. Seus acessos passam a aparecer como TESTE e não entram na contagem.
3. Teste "Concordo", uma busca, `/apagar` e "Usar sem registro".
4. Desative a suspensão automática do computador enquanto o bot estiver em uso.

Com os moradores, deixe que cada pessoa leia o aviso e toque no botão. Não toque por ela.

## No dia a dia

- **Atualizar preços:** repita o passo 6. O bot só mostra preços vistos nos últimos 15 dias (`VALIDADE_PRECO_DIAS`).
- **Ver os acessos, para o print do trabalho:** `.venv\Scripts\python gerenciar.py acessos`. Mostra nome, data e hora de quem concordou.
- **Quando chegar a `DATA_EXCLUSAO`:** `.venv\Scripts\python gerenciar.py apagar-registros`. Apague também os prints que não forem mais necessários. O bot para de registrar nessa data, mas não apaga sozinho.

## O que é guardado

Só de quem toca em "Concordo": nome no Telegram, número de identificação, data e hora do consentimento e de cada acesso. O produto pesquisado não é guardado, porque uma busca por remédio pode revelar algo sobre a saúde da pessoa. Quem recusa usa o bot normalmente. Se você mudar nome, contato ou prazo no `.env`, o bot mostra o aviso novo e pede a escolha outra vez.

Se quiser publicar o código, publique só os arquivos desta pasta, sem o `.env`. Não publique o `prototipo-codigo.py` antigo, que tem o token e a senha do banco. O `.gitignore` já o deixa de fora quando você usa o Git.

## O que mudou desde a Atividade I

- O código antigo dizia "hoje", mas buscava o menor preço de todo o histórico. Agora vale o preço mais recente de cada loja, dentro do prazo, e a data aparece na resposta.
- A busca ignora acentos e aceita frases como "quanto custa o arroz?".
- O bot mostra até três lojas por produto.
- **Os preços são digitados à mão e importados.** O relatório da Atividade I fala em Web Scraping, mas não há coleta automática no código daquele PDF nem nesta versão. Não diga no vídeo que ela existe.

## Testes automáticos

Usam nomes e preços fictícios, um banco separado e um Telegram simulado. Não servem como evidência de uso. Para rodar, crie um banco vazio chamado `radar_teste` e use:

```
.venv\Scripts\python -m pip install pytest
.venv\Scripts\python -m pytest
```
