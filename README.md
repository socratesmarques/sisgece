# SISGESE · IFCE Campus Maranguape

## Guia da versão em desenvolvimento

Consulte o [roadmap](ROADMAP.md), [operações](docs/OPERACAO.md) e [Web Push](docs/WEB-PUSH.md). Os identificadores técnicos sisgece permanecem.

- **Solicitante** — guarde o protocolo e a chave privada separadamente. Qualquer pessoa com a chave consegue consultar tipo, situação e etapa. O banco guarda somente o hash da chave. Feche o comprovante ao terminar em um aparelho compartilhado. Se perder a chave ou o envio ficar sem confirmação, procure a coordenação antes de abrir outro pedido. O protocolo não dá acesso à consulta.
- **Coordenação e superusuário** — selecione o período de cadastro no horário de Fortaleza. Os números abrem a fila correspondente. A média usa a decisão vigente. Reaberturas ficam sem tempo de decisão até nova análise. Conclusões também contam como aprovações. A maior espera considera os pendentes cadastrados no período. O CSV contém somente agregados.
- **Recepção e portaria** — use Aguardando minha função. Entrada termina na recepção. Saída exige conferência da recepção e confirmação da portaria. O comprovante não autoriza a movimentação.
- **Comunicação** — o formulário permite optar pelo WhatsApp no modo Evolution. A escolha não comprova titularidade do telefone. O modo legado processa clientes sem o campo conforme configuração. Para envio incerto, concilie antes de nova tentativa. O Push é exclusivo da equipe.
- **Atualização** — 016 acrescenta hashes opcionais de envio e consulta. 017 indexa a criação de pedidos ativos. Teste o tempo de criação do índice e o bloqueio de escritas com volume representativo. Use a mesma revisão na aplicação e nos workers.

## Funcionamento

Sistema de Gerenciamento de Entrada e Saída de Estudantes. O formulário recebe pedidos de entrada e de saída. Entradas e saídas ficam com situação PENDENTE para aprovação ou recusa pela coordenação ou pelo superusuário. A recusa exige uma mensagem ao solicitante. A aprovação de uma entrada não atesta o ingresso físico: a recepção ainda precisa confirmar a entrada, que é concluída nessa etapa, sem passar pela portaria. Para saídas, a recepção confere a autorização e a portaria registra a saída efetiva. Na página inicial, aluno ou responsável informa os dados declarados e recebe uma confirmação de cadastro com orientação de acompanhamento pelo WhatsApp quando o serviço está habilitado. O acompanhamento público é feito pelo WhatsApp quando o serviço está habilitado. O recibo indica que o pedido foi salvo. A coordenação verifica identidade, filiação e autorização pelos procedimentos institucionais antes de decidir.

Em **Área do funcionário**, a coordenação e o superusuário podem buscar, analisar, escrever mensagem pública e manter observações internas. A recepção confirma as entradas aprovadas (última etapa) e confere as saídas aprovadas. A portaria registra somente a saída efetiva depois da recepção. Cada confirmação identifica o funcionário e o instante no histórico. O superusuário administra contas e análises. As confirmações operacionais exigem o perfil da etapa. Reabrir a análise de uma saída invalida as duas etapas; corrigir a recepção também invalida a portaria. Reabrir a análise de uma entrada invalida sua confirmação na recepção; a coordenação pode corrigir o registro, exigindo nova confirmação. Os eventos anteriores permanecem disponíveis.

## Instalação nova com Docker

No PowerShell com Docker Desktop em modo Linux, ou no terminal Linux com Docker Engine, execute os comandos a partir da raiz do repositório. Reserve os nomes abaixo para esta instalação. Crie dois arquivos locais UTF-8, um valor por linha. Substitua SENHA_GERADA por uma senha longa aleatória idêntica em ambos.

**db.env.local**
```ini
POSTGRES_DB=sisgece
POSTGRES_USER=sisgece
POSTGRES_PASSWORD=SENHA_GERADA
```

**app.env.local**
```ini
PGHOST=sisgece-db
PGPORT=5432
PGDATABASE=sisgece
PGUSER=sisgece
PGPASSWORD=SENHA_GERADA
```

No Linux proteja esses arquivos com `chmod 600 *.env.local`. No Windows restrinja o acesso ao operador usando as permissões NTFS. Os parâmetros PG* são lidos diretamente pelo cliente PostgreSQL. A aplicação exige acesso de escrita e permissão para migrar as tabelas. É possível provisionar um banco e um usuário proprietário dedicados em um PostgreSQL administrado.

```sh
docker network create sisgece-net
docker volume create sisgece-dados
docker build -t sisgece:python .
docker run -d --name sisgece-db --network sisgece-net --restart unless-stopped --env-file db.env.local -v sisgece-dados:/var/lib/postgresql/data postgres:17
docker exec sisgece-db pg_isready -U sisgece -d sisgece
```

Aguarde o banco aceitar conexões. Escolha o comando de aplicação conforme o ambiente.

**Teste em localhost no Windows** (PowerShell, uma linha). LOCAL_HTTP=1 permite o cookie em HTTP no computador de teste.

```powershell
docker run -d --name sisgece-app --network sisgece-net --restart unless-stopped --env-file app.env.local -e LOCAL_HTTP=1 -p 127.0.0.1:8004:3000 sisgece:python
```

**Servidor Linux da rede interna** (com HTTPS). A aplicação usa cookies Secure por padrão. Configure no DNS interno o nome do servidor, ajuste o domínio em deploy/Caddyfile e configure o Caddy no host para encaminhar ao endereço abaixo. Use certificado institucional ou CA interna confiável nas estações. Libere a porta 443 para a rede autorizada e mantenha PostgreSQL e a porta 8004 privados. Não use LOCAL_HTTP em produção.

Para distinguir as estações, gere um segredo com `openssl rand -hex 32`. Configure o mesmo valor de `SISGECE_PROXY_SECRET` no app.env.local e no ambiente do serviço Caddy (por exemplo, um EnvironmentFile com acesso restrito). O Caddyfile substitui os cabeçalhos privados pelo endereço da conexão e pela credencial do proxy. Nunca inclua essa credencial nos logs. Se o segredo estiver ausente ou for diferente, os limites usam o endereço da conexão direta, que pode ser compartilhado pelo campus. Esta configuração pressupõe um único proxy de borda; valide a origem observada se houver NAT ou outro intermediário.

```sh
docker run -d --name sisgece-app --network sisgece-net --restart unless-stopped --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges --env-file app.env.local -p 127.0.0.1:8004:3000 sisgece:python
```

Crie explicitamente o primeiro superusuário e informe nome, usuário e senha (mínimo de 8 caracteres) no terminal interativo.

```sh
docker exec -it sisgece-app python backend/manage.py superuser
```

Abra http://localhost:8004 no teste local ou o domínio HTTPS no servidor. Entre em Área do funcionário e crie as contas da coordenação, recepção e portaria. A desativação e as mudanças de perfil invalidam as sessões da conta. O sistema preserva a identificação de quem atuou.

## Publicação e indexação no Google

Consulte o [guia de SEO e Search Console](docs/SEO.md) para configurar a URL canônica, validar o sitemap e solicitar a indexação da página inicial.

## Atualização e migração

Siga o [passo a passo de atualização do servidor](deploy/ATUALIZACAO.md) para atualizar com backup, validar a restauração, aplicar as migrações e preparar uma reversão.

Pare a aplicação antiga antes da migração. Identifique o banco, versão principal do PostgreSQL, rede e volume existentes com `docker inspect sisgece-db`. Mantenha esse banco e suas credenciais. Criar outro volume fará a instalação parecer vazia. Faça backup e ensaie a restauração antes da atualização. Use o procedimento de backup abaixo com os nomes reais do banco e usuário.

A migração 006 coloca as entradas anteriormente RECEBIDAS em PENDENTE, preservando dados e códigos de consulta. A migração 010 permite as etapas "aguardando recepção" e "entrada concluída". Pedidos de entrada aprovados após esta atualização exigem confirmação da recepção. Registros históricos já aprovados não são alterados automaticamente; entradas não passam pela portaria.

A inicialização aplica os scripts numerados de db em uma transação protegida por bloqueio. A tabela versoes controla reaplicações. A migração mantém IDs, estudantes, responsáveis, vínculos institucionais, datas e decisões. Copia os dados disponíveis no legado para consulta interna, com protocolo LEG-id. Como nenhum segredo foi entregue originalmente, esses registros ficam disponíveis somente à equipe. Tipos antigos diferentes de saída permanecem históricos. As contas antigas mantêm o estado ativo e o hash bcrypt e passam a coordenação. Crie uma conta distinta pelo comando superuser e revise os perfis. Na migração 005, o usuário é derivado da parte anterior ao @ do e-mail, em minúsculas. Nomes repetidos recebem sufixo numérico. Confira o identificador no diretório de funcionários ou com SELECT id,nome,usuario FROM administradores. As senhas existentes são preservadas. O histórico de solicitações fica na aba Histórico da área da equipe, com visibilidade limitada ao perfil. Sessões antigas exigem novo login.

Construa a imagem com outra etiqueta, pare e renomeie apenas o contêiner da aplicação, depois repita o comando docker run correspondente apontando para a imagem nova e o mesmo banco. Exemplo:

```sh
docker build -t sisgece:atualizada .
docker stop sisgece-app
docker rename sisgece-app sisgece-app-anterior
```

## Backup, restauração e diagnóstico

```sh
docker exec sisgece-db pg_dump -U sisgece -d sisgece -Fc -f /tmp/sisgece.dump
docker cp sisgece-db:/tmp/sisgece.dump ./sisgece.dump
docker logs --tail 100 sisgece-app
docker logs --tail 100 sisgece-db
docker inspect --format "{{.State.Health.Status}}" sisgece-app
```

Guarde o dump com acesso restrito. Para verificar restauração, copie-o para um banco de teste e restaure em um banco vazio separado:

```sh
docker cp ./sisgece.dump sisgece-db:/tmp/restaurar.dump
docker exec sisgece-db createdb -U sisgece sisgece_restaurado
docker exec sisgece-db pg_restore --exit-on-error -U sisgece -d sisgece_restaurado /tmp/restaurar.dump
```

Se uma migração falhar, examine os logs, confirme PGHOST, credenciais, rede e privilégios, corrija e reinicie a aplicação. Para reverter após a migração, restaure o backup anterior em banco separado e aponte a versão anterior para esse banco após verificar os dados. Avalie separadamente solicitações registradas depois do backup. O endpoint /api/ready verifica acesso ao esquema.

## Testes

Use Python 3.12 e PostgreSQL descartável. Configure PGHOST, PGPORT, PGDATABASE, PGUSER e PGPASSWORD para esse banco. No PowerShell use, por exemplo, `$env:PGHOST='localhost'`. A suíte cria e remove um esquema exclusivo. O teste de navegador envia pedidos fictícios na aplicação indicada por TEST_URL (padrão http://127.0.0.1:8004).

```sh
python -m pip install -r requirements.txt playwright
python -m unittest discover -s tests -v
python -m playwright install chromium
python tests/browser.py
```

A CI exercita PostgreSQL 17, a imagem Docker e Chromium. O navegador usa apenas arquivos locais ao servidor. Os limites usam janelas de dez minutos no PostgreSQL. Logins corretos não consomem tentativas. Após 15 falhas para o mesmo usuário e origem, novas tentativas dessa combinação são bloqueadas até a janela virar; após 60 falhas da mesma origem, o bloqueio vale para todos os usuários dessa origem. O formulário tem um contador independente.

## Notificações opcionais pelo WhatsApp

O SISGECE inclui consentimento específico, envio automático após autorização, revogação,
fila transacional e worker independente.
O provedor padrão é **mock**, sem rede ou cobrança. Telefones antigos não são
considerados autorizados. Nenhum envio real ocorre sem habilitação explícita.

Consulte [arquitetura, execução local, configuração Meta e operação](docs/NOTIFICACOES.md),
[variáveis de exemplo](.env.example) e [evidências de testes](docs/VALIDACAO-NOTIFICACOES.md).
Em desenvolvimento, após as migrações, execute `python -m backend.notifications.worker`
em outro terminal com o mesmo banco. A implantação exige um contêiner separado
para esse comando, sem portas públicas; consulte o roteiro antes de atualizar.

## Contexto para novas conversas e agentes de IA

Para transferir o conhecimento do projeto sem confundir implementação, PRs e implantação:

- [Briefing rápido do SISGECE](docs/BRIEFING_RAPIDO.md): visão geral e prompt pronto para novas conversas.
- [Contexto técnico completo](docs/CONTEXTO_PROJETO.md): arquitetura, regras, API, segurança, estado de PRs e roteiro de continuidade.

Esses documentos são uma fotografia datada; confirme a branch, o código e o servidor antes de assumir que algo já foi implantado.


## Mensagens automáticas personalizadas

O superusuário pode editar a **mensagem completa**, incluindo cabeçalho, corpo e assinatura, pré-visualizar, pausar e restaurar os oito avisos enviados via Evolution em **Área do funcionário → Mensagens automáticas**. As alterações valem para novos eventos; notificações já na fila preservam o corpo anterior. O histórico fica no PostgreSQL. Consulte [Editor de mensagens](docs/EDITOR-MENSAGENS.md) para limites, permissões e implantação.

## Notificações Web Push e PWA

O painel da equipe do SISGECE pode ser instalado na tela inicial. A central de avisos é exclusiva das contas administrativas e os destinatários são definidos pelo perfil. Funcionários podem ativar o Web Push em dispositivos individuais; alunos e responsáveis não precisam instalar nem autorizar notificações. A tela de bloqueio não expõe dados pessoais. O envio é independente do WhatsApp e exige worker próprio e chaves VAPID. Consulte [configuração e homologação](docs/WEB-PUSH.md).
