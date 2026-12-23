CREATE TABLE IF NOT EXISTS produtos (
    id    SERIAL PRIMARY KEY,
    nome  TEXT NOT NULL,
    chave TEXT NOT NULL UNIQUE  -- nome sem acento e em minúsculas
);

CREATE TABLE IF NOT EXISTS estabelecimentos (
    id    SERIAL PRIMARY KEY,
    nome  TEXT NOT NULL,
    chave TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS historico_precos (
    produto_id         INTEGER NOT NULL REFERENCES produtos (id),
    estabelecimento_id INTEGER NOT NULL REFERENCES estabelecimentos (id),
    preco              NUMERIC(10, 2) NOT NULL CHECK (preco > 0),
    coletado_em        DATE NOT NULL,
    PRIMARY KEY (produto_id, estabelecimento_id, coletado_em)
);

-- Só entra aqui quem tocou em "Concordo".
CREATE TABLE IF NOT EXISTS usuarios (
    telegram_id   BIGINT PRIMARY KEY,
    nome          TEXT NOT NULL,
    aviso_versao  TEXT NOT NULL,
    consentiu_em  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- O produto pesquisado não é guardado: buscas de remédio revelam dados de saúde.
CREATE TABLE IF NOT EXISTS acessos (
    id          BIGSERIAL PRIMARY KEY,
    telegram_id BIGINT NOT NULL REFERENCES usuarios (telegram_id) ON DELETE CASCADE,
    tipo        TEXT NOT NULL CHECK (tipo IN ('entrada', 'consulta')),
    acessado_em TIMESTAMPTZ NOT NULL
);
