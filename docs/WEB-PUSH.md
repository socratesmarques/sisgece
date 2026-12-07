# Web Push / PWA

O formulário público não tem conta autenticada. A adesão é por navegador, mediante consentimento, antes do envio do pedido. O cookie HttpOnly identifica apenas as solicitações enviadas pelo próprio navegador enquanto inscrito; não é uma prova de identidade. Não há pesquisa de pedidos por CPF, matrícula, protocolo ou código. Dispositivos independentes não compartilham histórico. Não usar dispositivo compartilhado para receber avisos. Excluir a inscrição remove o histórico local do servidor; pedidos existentes permanecem intactos.

Os avisos de cadastro, decisão, recepção, portaria e correções são criados na mesma transação do pedido. A tela bloqueada recebe texto genérico, sem dados pessoais, nome ou decisão. O toque abre a central pública de notificações; não concede acesso à área de funcionários. A central mostra até 50 avisos e permite marcar todos como lidos. O superusuário pode enviar comunicados gerais; nunca incluir dados pessoais no comunicado. A autorização por solicitação é automática, não permite escolher arbitrariamente estudantes. O WhatsApp permanece independente.

## Configuração e implantação

Desabilitado por padrão. Configure em app.env.local (também no worker):

    SISGECE_PUSH_ENABLED=1
    SISGECE_VAPID_PUBLIC_KEY=<chave pública P-256 base64url não comprimida>
    SISGECE_VAPID_PRIVATE_KEY=<chave privada DER base64url ou caminho de arquivo PEM montado somente leitura>
    SISGECE_VAPID_SUBJECT=mailto:contato-institucional@example.org

Gere um par VAPID com ferramenta confiável (por exemplo, py-vapid ou web-push). Guarde a chave privada fora do Git. Não rotacione sem planejar nova inscrição dos dispositivos. A imagem inclui pywebpush. Faça backup e siga deploy/ATUALIZACAO.md. A migração 014 é aditiva. Após iniciar a aplicação com as variáveis e o mesmo PostgreSQL, execute em contêiner separado, sem publicar portas:

    docker run -d --name sisgece-push --network sisgece-net --restart unless-stopped --env-file app.env.local sisgece:atualizada python -m backend.push_worker

O worker precisa de saída HTTPS para os serviços de push do navegador; não precisa de Firebase próprio. Limite a rede de saída conforme a política institucional. Não há garantia de entrega; os serviços externos e o sistema operacional podem atrasar, suprimir ou duplicar mensagens. Reenvios têm limite e tags estáveis. Inscrições expiram em 90 dias e avisos em 30 dias; desativar apaga a inscrição, e o worker remove endpoints 404/410. Após expiração ou troca de chave, reative as notificações. A central não armazena dados dos pedidos no service worker.

## Validação

Execute a suíte existente e os testes de validação do Web Push em banco descartável. Em HTTPS com VAPID configurado e worker iniciado, use dados fictícios: instale na tela inicial (iOS 16.4+ exige instalação), ative por gesto, envie pedido, aprove/reprove na coordenação, feche o PWA e confira o aviso e a central ao tocar. Repita com outro navegador para verificar isolamento, recusa de permissão, revogação e comunicado geral. Teste Android, iOS e desktop reais; ícones/contadores dependem da plataforma. O Service Worker não oferece modo offline nem cache de dados pessoais. Não homologado em dispositivos físicos neste PR.
