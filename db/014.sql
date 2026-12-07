-- Web Push: consentimento por dispositivo, sem acesso público aos dados dos pedidos.
CREATE TABLE push_dispositivos (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    token_hash text NOT NULL UNIQUE,
    endpoint text NOT NULL UNIQUE,
    p256dh text NOT NULL,
    auth text NOT NULL,
    criado_em timestamptz NOT NULL DEFAULT now(),
    expira_em timestamptz NOT NULL DEFAULT now() + interval '90 days'
);
CREATE TABLE push_pedidos (
    dispositivo bigint NOT NULL REFERENCES push_dispositivos(id) ON DELETE CASCADE,
    solicitacao integer NOT NULL REFERENCES solicitacoes(id) ON DELETE CASCADE,
    PRIMARY KEY (dispositivo, solicitacao)
);
CREATE INDEX push_pedidos_solicitacao ON push_pedidos(solicitacao);
CREATE TABLE push_avisos (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dispositivo bigint NOT NULL REFERENCES push_dispositivos(id) ON DELETE CASCADE,
    evento bigint REFERENCES eventos(id),
    solicitacao integer REFERENCES solicitacoes(id) ON DELETE CASCADE,
    texto text NOT NULL,
    criado_em timestamptz NOT NULL DEFAULT now(),
    lido boolean NOT NULL DEFAULT false,
    estado text NOT NULL DEFAULT 'pending' CHECK (estado IN ('pending','sent','failed')),
    tentativas integer NOT NULL DEFAULT 0,
    proxima_tentativa timestamptz NOT NULL DEFAULT now(),
    UNIQUE(dispositivo, evento)
);
CREATE INDEX push_avisos_fila ON push_avisos(proxima_tentativa,id) WHERE estado='pending';
CREATE INDEX push_avisos_dispositivo ON push_avisos(dispositivo,id DESC);
