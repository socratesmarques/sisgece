# SISGESE — integração dev/evolucao-institucional-sisgese
Base main 47c9873. Sem implantação, merge ou PR. Dados sintéticos e provedor mock.

|Fase|Prioridade|Depende de|Responsável|Estado e commits|
|---|---|---|---|---|
|0 Ambiente, migrações, referência|P0|main|orquestração|Postgres 17 local sisfixture47, Python 3.12, Chromium. CI push sem filtro. Regressão em curso|
|1 Formulários, validação, deduplicação|P0|0|backend e frontend|79e0340, 3f0f47e em validação|
|2 Público, fila, detalhes e histórico|P1|1|frontend|3f0f47e, d3f34b9 em validação|
|3 Indicadores e relatórios|P1|2|backend como especialista de dados|em integração|
|4 Consulta privada, push e comunicação|P1|1,2|backend e push|79e0340, 39afb70 em validação|
|5 Planos, workers e recuperação|P1|3,4|dados e push como especialista de infraestrutura|em curso|
|6 Regressão e documentação|P0|1 a 5|orquestração e frontend|em curso|

Referência Windows, mediana de 10 GET locais Waitress com PostgreSQL Docker, sob carga de testes. Início 2,06 ms, prontidão 28,84 ms. Capturas originais em ../sisbase-{390,1280}.png e ../sisbase-admin-{390,1280}.png. Sem extrapolar para produção.
Primeira conexão durante boot recusada, migração repetida após prontidão. Erros no atualizador e testes de fluxo na base Windows, diagnosticar em Linux. Homologação física Android/iPhone e provedores institucionais pendente.

## Integração e validação de 13/12/2026

Fases 0–6 implementadas para homologação. Três agentes com cinco especialidades. Frontend cuidou de UI e Playwright, backend também assumiu dados e desempenho, push também assumiu infraestrutura e recuperação. Orquestração integrou arquivos, testes e documentação.

- Fase 0. Base Windows com 78 testes, 6 falhas e 5 erros, incluindo caminhos Bash incompatíveis, conexão e login. Browser original falhou na espera do painel, browser_notifications passou. Docker construído localmente. Backup de base de 15 migrações restaurado em recovery47.
- Fases 1 e 2. 79e0340, 3f0f47e, d3f34b9 e b80a727. Chave de idempotência vale para a mesma tentativa enquanto a página estiver aberta. Duplicata retorna 409. Nenhuma liberação automática. Sem regra nova de CPF, calendário ou limite de horário sem definição institucional.
- Fase 3. 0a95496 e d578176. CSV agregado, leitura por coordenação e superusuário. 7 testes de fluxo e 1 de indicadores passaram isoladamente.
- Fase 4. 39afb70 e 79e0340. Consulta restrita pela posse da chave, sem identificação pessoal. Uso de clientes antigos sem consentimento explícito precisa de decisão institucional antes da implantação. Sem envio real.
- Fase 5. e2de290 e d3309ef. EXPLAIN ANALYZE BUFFERS com 50 mil registros fictícios e contagem de pedidos ativos e pendentes nas últimas 24 horas. 569 blocos em varredura sequencial contra 23 com índice parcial. 15,186 ms na primeira execução contra 0,369 ms na terceira, com possível efeito de cache. Medianas HTTP vis48 em 10 GETs, início 2,54 ms e prontidão 31,00 ms. Sem evidência de ganho HTTP.
- Fase 6. d9bd2a8, d4a54c7, b80a727 e c65135c. Orçamento JS público de 10 KiB bruto e 4 KiB gzip inclui acompanhamento. Ambos Playwright passaram em vis48, quatro perfis, máscaras, consulta, histórico e exclusão. Larguras 390, 768, 1024, 1280 e 1440. Capturas em ../sisgese-dev-{390,1280}.png e ../sisgese-dev-admin-{390,1280}.png.
- CI inicial 49061617031 falhou durante integração. [CI 49061824598](https://github.com/socratesmarques/sisgece/actions/runs/49061824598) passou em d4a54c7 incluindo 80 testes, Docker, migração repetida, sondas, browsers e worker mock. Arquivo tar gerado no Windows levou CRLF para Bash no teste Linux local. b80a727 fixa LF. Verificar a execução do último push em Actions.
- Restam homologação em dispositivos físicos, teste de provedor autorizado, revisão institucional de contato, calendário e retenção, e ensaio de migração em volume representativo. Nenhuma alteração em produção. PR depende de autorização.

## Revisão independente pré-PR

Três revisores avaliaram privacidade e permissões, dados e concorrência, interface e acessibilidade. Correções d3689ec e f5769d1 alinham etapas e indicadores a aprovações válidas, preservam a consulta histórica, limpam dados residuais, atualizam totais após ações e tratam sessão expirada e navegadores sem randomUUID. A suíte Linux passou com 81 testes. Na regressão local, corrigimos a posição da espera do Playwright pela atualização dos indicadores e bloqueamos o botão de login até concluir a verificação de sessão. O resultado do CI referente à revisão final acompanha o PR. Permanecem as ressalvas de homologação física, contato legado e validação institucional.
