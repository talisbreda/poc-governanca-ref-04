-- Esquema da PoC REF-04. Executado por um papel administrador.
-- O papel da aplicação (ref04_app) só pode ler e inserir no ledger.

CREATE TABLE IF NOT EXISTS aprovadores (
    id            TEXT PRIMARY KEY,
    nome          TEXT NOT NULL,
    papel         TEXT NOT NULL,
    serventia     TEXT NOT NULL,
    chave_publica TEXT NOT NULL,
    ativo         BOOLEAN NOT NULL DEFAULT TRUE
);

-- Registro local: alvo das operações, carregado a partir do snapshot da API do REF.
CREATE TABLE IF NOT EXISTS registros (
    matricula TEXT PRIMARY KEY,
    ato       JSONB NOT NULL,
    versao    INTEGER NOT NULL DEFAULT 1
);

-- Conflitos registrados por pessoa (sinal de contexto do classificador de risco).
CREATE TABLE IF NOT EXISTS conflitos (
    id_pessoa  TEXT PRIMARY KEY,
    quantidade INTEGER NOT NULL
);

-- Conteúdo das solicitações (contém dados pessoais; fica fora do ledger).
CREATE TABLE IF NOT EXISTS solicitacoes (
    id_operacao   UUID PRIMARY KEY,
    conteudo      JSONB NOT NULL,
    atualizado_em TEXT NOT NULL
);

-- Ledger de evidências: append-only, encadeado por hash e assinado pelo serviço.
-- Guarda apenas hashes e metadados mínimos.
CREATE TABLE IF NOT EXISTS eventos (
    seq                BIGINT PRIMARY KEY,
    id_operacao        UUID,
    tipo               TEXT NOT NULL,
    payload            JSONB NOT NULL,
    registrado_em      TEXT NOT NULL,
    hash_anterior      TEXT NOT NULL,
    hash_evento        TEXT NOT NULL UNIQUE,
    assinatura_servico TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS eventos_operacao ON eventos (id_operacao);
CREATE INDEX IF NOT EXISTS eventos_nonce ON eventos ((payload -> 'envelope' ->> 'nonce'));

CREATE OR REPLACE FUNCTION ledger_somente_insercao() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'ledger append-only: % bloqueado em eventos', TG_OP;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS eventos_sem_alteracao ON eventos;
CREATE TRIGGER eventos_sem_alteracao BEFORE UPDATE OR DELETE ON eventos
    FOR EACH ROW EXECUTE FUNCTION ledger_somente_insercao();
DROP TRIGGER IF EXISTS eventos_sem_truncate ON eventos;
CREATE TRIGGER eventos_sem_truncate BEFORE TRUNCATE ON eventos
    FOR EACH STATEMENT EXECUTE FUNCTION ledger_somente_insercao();

-- Primeira camada: privilégios. Segunda camada: triggers.
-- Nenhuma das duas segura um superusuário; a garantia vem da verificação criptográfica.
GRANT USAGE ON SCHEMA public TO ref04_app;
REVOKE ALL ON eventos FROM ref04_app;
GRANT SELECT, INSERT ON eventos TO ref04_app;
GRANT SELECT, INSERT, UPDATE ON aprovadores, registros, solicitacoes, conflitos TO ref04_app;
