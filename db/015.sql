-- Revogar inscrições públicas antigas; não é possível atribuí-las a funcionários.
DELETE FROM push_dispositivos;
ALTER TABLE push_dispositivos ADD COLUMN funcionario integer NOT NULL REFERENCES administradores(id) ON DELETE CASCADE;
ALTER TABLE push_dispositivos ADD COLUMN perfil text NOT NULL;
CREATE INDEX push_dispositivos_funcionario ON push_dispositivos(funcionario);
-- A central existe mesmo sem autorização de push no dispositivo.
CREATE TABLE push_equipe_avisos (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    funcionario integer NOT NULL REFERENCES administradores(id) ON DELETE CASCADE,
    perfil text NOT NULL,
    evento bigint NOT NULL REFERENCES eventos(id),
    solicitacao integer REFERENCES solicitacoes(id) ON DELETE CASCADE,
    texto text NOT NULL,
    criado_em timestamptz NOT NULL DEFAULT now(),
    lido boolean NOT NULL DEFAULT false,
    UNIQUE(funcionario, evento)
);
CREATE INDEX push_equipe_avisos_funcionario ON push_equipe_avisos(funcionario,id DESC);
