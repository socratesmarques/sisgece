-- Período dos relatórios, independente da situação administrativa.
CREATE INDEX solicitacoes_ativas_cadastro
    ON solicitacoes (criado_em) WHERE excluida_em IS NULL;
