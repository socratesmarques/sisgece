# Publicação e indexação do SISGECE

O endereço informado na página do repositório, `https://lsd.maranguape.ifce.edu.br:8003/`, respondeu com o formulário público do SISGECE ao preparar esta alteração. A porta `8003` faz parte da origem. O nome SISGECE é a marca atual. O JSON-LD usa como nome alternativo a grafia SISGESE, já usada no cabeçalho do sistema.

## Configuração em produção

1. Confirme que o endereço HTTPS final continua servindo a página inicial sem login e está acessível fora da rede do campus. Se o endereço mudar, use a nova origem em toda a configuração.
2. Defina `SISGECE_PUBLIC_URL=https://lsd.maranguape.ifce.edu.br:8003` no arquivo de ambiente da aplicação, ou use a origem HTTPS confirmada no passo anterior. Inclua a porta quando aplicável. Configure somente a origem, sem caminho, parâmetros ou fragmentos. Ambientes internos e de homologação devem deixar essa variável vazia. Com a variável ausente ou inválida, a aplicação anuncia `noindex` e `/sitemap.xml` responde `404`.
3. Se optar pela verificação por tag HTML do Search Console, configure `SISGECE_GOOGLE_SITE_VERIFICATION` com o valor de `content` fornecido pelo Google para a propriedade de prefixo de URL. Mantenha a variável vazia se usar outro método de verificação. Recrie o contêiner da aplicação com a imagem atualizada e o arquivo de ambiente, seguindo o [guia de atualização](../deploy/ATUALIZACAO.md).
4. Confira o HTML da página inicial e a resposta de `/robots.txt` e `/sitemap.xml` na origem publicada. A URL canônica, `og:url`, `WebSite.url` e a única entrada no sitemap devem apontar para a mesma página inicial. Confira o certificado HTTPS, o favicon, a imagem Open Graph e, se configurada, a meta tag de verificação.

## Indexação e privacidade

Use no [Google Search Console](https://search.google.com/search-console) uma propriedade de **prefixo de URL** com a origem publicada completa, inclusive a porta. Depois de verificar a propriedade, envie `sitemap.xml` em **Sitemaps**. Em **Inspeção de URL**, teste o URL publicado da página inicial e solicite a indexação dessa página. Acompanhe a cobertura pelo Search Console. O Google decide quando indexar e quais resultados mostrar.

O sitemap contém apenas `/`, que exibe um formulário vazio para visitantes. `robots.txt` anuncia o sitemap e permite ao rastreador ler `X-Robots-Tag: noindex` na área da equipe, nas APIs e nas respostas de erro. Nenhum desses endereços internos é listado no sitemap ou no `robots.txt`. Os dados continuam protegidos pelas regras de autenticação e autorização da aplicação. Mantenha dados pessoais, recibos e documentos de estudantes fora do diretório de arquivos estáticos.

- [Diretrizes do Google para `noindex`](https://developers.google.com/search/docs/crawling-indexing/block-indexing)
- [Verificação da propriedade no Search Console](https://support.google.com/webmasters/answer/9008080?hl=pt-BR)
- [Envio de sitemaps](https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap)
