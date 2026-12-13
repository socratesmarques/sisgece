# Operação do SISGESE

O Waitress atende na porta 3000 do contêiner. O exemplo de Caddy usa
`127.0.0.1:8004`. O atualizador específico da Evolution exige
`127.0.0.1:18081`. Conferir a porta publicada com `docker port sisgece-app 3000/tcp`
e o destino efetivo do proxy antes de atualizar. Não trocar a porta de uma
instalação existente por causa do exemplo. Manter o acesso restrito ao
loopback e as configurações de HTTPS e segredo de proxy alinhadas.

## Sinais de saúde

- Aplicação web usa `/api/ready` para verificar acesso ao banco e sessões.
- Para cada worker, substituir o healthcheck HTTP herdado da imagem, em
  homologação, por `--health-cmd="python /app/worker_health.py push"` ou
  `--health-cmd="python /app/worker_health.py whatsapp"` com intervalo de
  60 segundos, timeout de 10 segundos e três falhas consecutivas.
  Remover a opção conflitante `--no-healthcheck` ao usar a sonda.
- A sonda somente lê o banco. Código 1 indica erro de banco ou espera
  superior a dez minutos após o horário de tentativa ou fim da reserva.
  Uma fila vazia não comprova disponibilidade do serviço externo nem do
  processo. Verificar também o estado dos contêineres, reinícios e registros.
  Investigar autorizações e limites de envio antes de atribuir atrasos a falhas.
- Não reenviar mensagens incertas automaticamente. Conferir o estado com
  o provedor antes de qualquer intervenção.

## Recuperação

Seguir [o procedimento completo](../deploy/ATUALIZACAO.md). Parar aplicação
e ambos os workers antes do backup consistente. Preservar a imagem anterior
e uma cópia restrita do dump fora do servidor. Restaurar o arquivo em banco
novo e isolado com `pg_restore --exit-on-error --no-owner --no-acl`.
Conferir versões, contagens de contas, pedidos e eventos. Reaplicar migrações
no ambiente de teste com as entregas reais desativadas e validar perfis.
O teste de leitura do arquivo pelo atualizador não substitui a restauração.
Antes de uma reversão, conciliar gravações posteriores ao backup e envios
já aceitos, mantendo as filas paradas até a validação.
