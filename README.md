# Diário Alvinegro

Agregador de notícias do Corinthians em formato de jornal. Cada história aparece **uma vez**: a
versão do veículo mais bem avaliado é a principal, e as demais ficam no fim dela, em
"Também em", com uma bolinha nas cores do veículo e o título.

## Como usar

Dê dois cliques em `iniciar.bat`, ou rode:

```
python run.py servir --abrir     # http://127.0.0.1:8000, atualiza a cada 10 minutos
python run.py                    # gera o site uma vez na pasta public/
python -m unittest discover -s tests
```

Requer Python 3.10 ou mais novo, sem bibliotecas extras. A pasta `public/` é um site estático.

## Modal de leitura

Clicar num título abre um modal sobre a capa: título, linha fina, assinatura, foto com crédito,
**pontos principais**, todas as fontes e o link para o original. As fontes não aparecem na capa.

Os pontos principais têm dois níveis:

- **Sem custo (padrão):** até 3 frases-chave selecionadas da matéria principal (no máximo 500
  caracteres e nunca mais que um quarto da reportagem, `data/trechos.json`), mais o que os resumos
  das outras fontes acrescentarem, sempre com o crédito. São frases originais dos veículos, não um
  resumo reescrito: avalie os termos de uso antes de publicar o site.
- **Com `--resumos-ia` (tem custo):** o Claude Haiku 5.5 lê **só a matéria principal** e escreve
  introdução (até 100 caracteres), parte principal (até 300) e encerramento (até 100, vazio quando a
  reportagem não traz um próximo passo). O código descarta resumo com número que não está na
  reportagem ou com 12 palavras seguidas copiadas; isso não garante que o resumo esteja certo.
  Cada notícia é resumida uma vez (`data/sinopses.json`), com no máximo 2 tentativas. **Não há
  cota diária** (opcional: `TIMAO_IA_TETO_DIARIO`). Sem `ANTHROPIC_API_KEY`, vale a versão gratuita. No computador:
  `pip install anthropic==2.14.0`. **Testado sem a API real.** O modelo pode ser trocado em
  `TIMAO_IA_RESUMO`. `--ia` (usado na publicação) liga também o juiz de repetidas, no Haiku 5.5, sem cota diária.

**Campinho:** a escalação é desenhada num campo (`timao/campo.py`, sem IA). As posições são
aproximadas: seguem os setores separados por `;` e a ordem direita-esquerda do texto. Se não der
para posicionar os 11, aparece a lista em texto.

**Placar e gols:** matérias de gols e de tempo real são relidas a cada atualização, e a IA só é
chamada se o texto mudar (`timao/gols.py`). O placar é calculado pelos gols citados; jogador não
citado derruba o painel. Não é tempo real: só muda quando o site é publicado de novo, e o código não
consegue saber se a reportagem deixou de citar algum gol.

**O que disseram:** a IA escolhe até 3 falas; o código só aceita as que estão na reportagem com as
mesmas palavras, como citação e sem corte no meio da frase (`timao/aspas.py`), com o nome do autor
citado perto. Isso não garante que a fala foi atribuída à pessoa certa quando várias falam.

**Listas completas:** em matéria de escalação, os 11 nomes são copiados da reportagem (sem IA e sem
limite de caracteres, `timao/escalacao.py`). Outras listas prometidas no título (relacionados,
desfalques, pendurados) vêm da IA num campo à parte; todos os itens precisam estar na matéria, mas
o código não garante que a IA não omitiu algum.

O texto completo não é copiado para o site.

## Regra das fontes: só veículos que não cobram para ler notícias

Tudo fica em `config/fontes.json`:

- `veiculos`: liberados, cada um com sua `reputacao` (critério editorial, ajuste como quiser).
- `veiculos_pagos`: bloqueados, com o motivo. Não aparecem como principal, como fonte adicional,
  em fotos nem no histórico. O domínio mais específico vence (`folha.uol.com.br` não passa como UOL).
- Veículo fora das duas listas é descartado e listado em `data/relatorio.md`.

A classificação foi feita em 29/11/2026 por amostragem (poucas matérias por veículo, marcas de
paywall no código e buscas). A CBN não pôde ser testada. O bloqueio é por veículo; o site **não**
verifica matéria por matéria. Políticas de acesso mudam, então revise a lista de tempos em tempos.
UOL e Correio do Povo ficaram de fora por dúvida. Para liberar um veículo, mova-o para `veiculos`
(com `reputacao` e `dominios`) e, se quiser, acrescente o feed ou a busca dele.

## O rival

`assuntos_bloqueados`, em `config/fontes.json`, lista os termos do Palmeiras. A regra (em
`timao/bloqueio.py`):

- **Fica fora** o dia a dia dele: festa, diretoria, elenco, opinião e provocações, mesmo que a
  manchete cite o Corinthians. Se um veículo revelar na manchete que a história é do rival, caem
  todas as versões dela.
- **Aparece** o clássico (Corinthians x Palmeiras, dérbi) e a notícia do Corinthians que só cita o
  rival (um "ex-Palmeiras", uma proposta por um jogador, uma lista de clubes).

A decisão é feita por padrões de texto e pode errar em manchetes incomuns. O conteúdo das fotos não
é analisado. O que foi removido aparece em `data/relatorio.md`; ao achar um erro, crie um teste.

## Como as repetidas são identificadas

| Camada | O que faz |
|---|---|
| 0. Vetos | Nunca junta modalidades (masculino, feminino, base, futsal), adversários, placares ou times em foco diferentes; separa guia, tempo real, opinião, perfil, palpite e explicador; janela de 48 h |
| 1. Link | Mesma URL, ignorando rastreadores |
| 2. Título | Título idêntico ou quase idêntico |
| 3. Evento | Cobertura do mesmo jogo, provável escalação, relacionados, mesmo anúncio sobre a mesma pessoa |
| 4. Fala | Mesma declaração entre aspas |
| Pauta | Mesma foto, assunto e texto com outra redação, até do mesmo veículo (o outro título vai para "Também em") |
| 5. Semelhança | Palavras ponderadas pela raridade (TF-IDF), radicais e sinônimos do futebol, nomes próprios |
| 6. IA (opcional) | O Claude decide os casos duvidosos |

Proteções: um grupo não cresce em cascata (o novo texto precisa parecer com o principal), e um
desdobramento publicado pelo mesmo veículo não é escondido. **Na dúvida, não junta.** Por isso
algumas histórias ainda podem aparecer duas vezes, principalmente com manchetes muito diferentes.

`data/relatorio.md` mostra, a cada edição, o que foi juntado e por qual camada, os casos
duvidosos e a saúde de cada fonte. Ao achar um erro, transforme-o em teste em `tests/test_dedup.py`.

## Camada de IA (opcional, com custo)

```
pip install anthropic
set ANTHROPIC_API_KEY=sua-chave
python run.py servir --ia
```

Julga no máximo 80 pares novos por atualização e guarda os vereditos em `data/ia_cache.json`.
Não passa por cima dos vetos, e se falhar o site continua com as outras camadas. O modelo padrão é
`claude-opus-5-5`; a variável `TIMAO_IA_MODELO` troca o modelo (um menor custa menos).
Esta camada foi testada só com um cliente simulado, **ainda não com a API real**.

## Como o site evita notícia velha

- A coleta usa só feeds e sitemaps de notícias publicados pelos próprios veículos (`config/fontes.json`).
  O Google News **não é usado**: ele já apresentou matéria antiga com data de hoje.
- Cada matéria é aberta no portal para conferir a data publicada na página; se ela for bem mais
  antiga que a do feed, vale a da página. Data antiga no endereço também reprova.
- Só aparece o que foi publicado nas últimas 48 h. O que foi barrado por redatação aparece em
  `data/relatorio.md`. Se a página não puder ser lida ou não informar data, vale a data do feed.

## Limites conhecidos

- Terra, Itatiaia, CBN, Corinthians (oficial), Exame, Goal e Poder360 continuam liberados, mas estão
  **sem coleta**: não foi configurado para eles um feed ou sitemap de notícias com data.
- Somente fontes em português.
- Feeds e sitemaps podem mudar sem aviso; a saúde das fontes aparece no relatório.
- O site mostra título, trecho curto e imagem, com link para o original. As fotos são carregadas dos
  servidores dos veículos. Antes de publicar na internet, avalie os termos de uso e direitos de
  imagem de cada fonte.
