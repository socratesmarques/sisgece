# Web Push administrativo / PWA

A central mostra 50 avisos por página, com leitura individual ou em lote. O painel de diagnóstico indica modo de abertura, registro do serviço e última sincronização. A aceitação pelo provedor não comprova exibição. A limpeza ocorre na partida do worker e a cada 15 minutos, em transação separada. Mesmo entre limpezas, o worker ignora pendências com mais de 24 horas e dispositivos vencidos.

Homologação física pendente em iPhone e Android. Com contas fictícias em homologação, conferir instalação, permissão negada, inscrição voluntária, tela bloqueada, abertura da central e revogação no logout. Testes com transporte simulado não comprovam entrega física.

Alunos e responsáveis enviam solicitações pelo formulário público normalmente, sem instalação, inscrição, cookie push ou permissão de notificações. O WhatsApp continua independente e usa a configuração existente. O Web Push e a central de avisos são exclusivos das contas autenticadas da equipe.

## Destinatários

| Evento | Contas ativas |
|---|---|
| Nova solicitação, reprovação, reabertura | Coordenação e superusuário |
| Aprovação e correção de recepção (pedido aprovado) | Coordenação, superusuário e recepção |
| Confirmação de recepção de saída e correção de portaria | Coordenação, superusuário e portaria |
| Confirmação final de entrada ou saída | Coordenação e superusuário |
| Comunicado geral | Todas as funções da equipe |

A central da conta existe mesmo quando o Web Push está desabilitado ou não autorizado. A entrega ao sistema operacional exige inscrição voluntária em cada dispositivo. No iOS 16.4+, instale o painel /equipe na Tela de Início e permita notificações por gesto. A equipe acessa a aba Notificações para ativar, desativar, testar só o dispositivo atual e ler avisos; o sino mostra a quantidade não lida. Os avisos são vinculados à conta e ao perfil, sem CPF, matrícula ou código de solicitação. A tela bloqueada recebe texto genérico, sem dados pessoais; o toque abre /equipe#notificacoes, exigindo login quando a sessão expirar. O superusuário envia comunicados internos sem dados pessoais.

A inscrição dura até 90 dias; a central guarda avisos por 30 dias. Logout explícito revoga a inscrição do navegador; expiração natural da sessão não impede entrega de aviso genérico, mas exige login para abrir o painel. Alterações de conta revogam dispositivos; mudança de perfil ou desativação remove avisos antigos. Não ative em aparelhos compartilhados. Cada conta tem seu próprio histórico; marcar lidos não altera outras contas. O teste individual não envia a outros dispositivos. Entrega pelo provedor não garante exibição no aparelho.

## Configuração e implantação

Reutilize o par VAPID existente, sem regenerar. No lsdserver, as variáveis ficam em ~/evolution-sisgece/sisgece-prod-evolution.env; instalações genéricas podem usar app.env.local.

    SISGECE_PUSH_ENABLED=1
    SISGECE_VAPID_PUBLIC_KEY=<chave pública P-256 base64url>
    SISGECE_VAPID_PRIVATE_KEY=<chave privada base64url ou caminho PEM montado somente leitura>
    SISGECE_VAPID_SUBJECT=mailto:contato-institucional@example.org

A migração 015 revoga todas as inscrições públicas antigas e seus avisos; não tenta atribuí-los a funcionários. Mantém solicitações, contas, eventos, histórico e WhatsApp. A tabela legada push_pedidos permanece vazia para compatibilidade estrutural. Os funcionários precisam ativar de novo no painel. Não reative a versão pública antiga em um banco já migrado sem avaliar compatibilidade.

**No lsdserver:** siga o roteiro de backup e atualização; pare o worker push antigo antes da migração. Não altere o estado do worker WhatsApp nesta operação. O atualizador Evolution ainda não administra o worker push, portanto recrie-o com a imagem do app depois de confirmar /api/ready.

    cd ~/sisgece
    git pull --ff-only origin main
    bash deploy/atualizar-sisgece-evolution.sh --check
    docker stop sisgece-push
    bash deploy/atualizar-sisgece-evolution.sh --apply

Somente após o sucesso do atualizador, confirme a migração 015 e recrie o worker antigo:

    docker rm sisgece-push
    docker run -d --name sisgece-push --network sisgece-net --restart unless-stopped --no-healthcheck --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges --env-file "$HOME/evolution-sisgece/sisgece-prod-evolution.env" "$(docker inspect -f '{{.Config.Image}}' sisgece-app)" python -m backend.push_worker
    docker logs --tail 50 sisgece-push

Se a atualização falhar, mantenha o worker push parado até avaliar o estado da migração e recuperar a versão compatível. Não restaure inscrições públicas nem inicie envios WhatsApp acumulados sem autorização. Caso ainda não exista o contêiner push, omita os comandos stop e rm.

## Validação

Use ambiente de homologação com contas e dados fictícios. Confirme que o público recebe 401 nas APIs push; que uma nova solicitação pública sem cookie aparece na central da coordenação e superusuário; que aprovação notifica recepção e saída confirmada pela recepção notifica portaria; que entrada não gera aviso à portaria. Verifique isolamento entre contas, alteração de perfil, logout, recusa de permissão e comunicado geral. O botão de teste envia apenas ao dispositivo inscrito atual.

O worker registra apenas o ID interno do aviso, código HTTP e tentativa, sem endpoint, telefone, chave ou texto. Consulte a última entrega na central e os logs. O service worker não guarda páginas ou dados pessoais em cache. Teste em iPhone, Android e desktop reais antes de considerar a entrega homologada.
