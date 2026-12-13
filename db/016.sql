-- Os códigos de consulta antigos permanecem em segredo, sem reutilização.
ALTER TABLE solicitacoes
    ADD COLUMN consulta_hash text,
    ADD COLUMN envio_hash text;

CREATE UNIQUE INDEX solicitacoes_consulta_privada
    ON solicitacoes (consulta_hash) WHERE consulta_hash IS NOT NULL;
CREATE UNIQUE INDEX solicitacoes_envio_unico
    ON solicitacoes (envio_hash) WHERE envio_hash IS NOT NULL;
