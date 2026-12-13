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
