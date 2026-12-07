---
name: ideia
description: Levar uma ideia (uma issue `ideia`, ou uma linha do docs/ideias.md num repo ainda não migrado) até uma feature spec em docs/features/, ou varrer todas as ideias numa sessão de brainstorm. Usar quando ele pedir para desenvolver, detalhar, triar ou varrer ideias, ou para escrever ou atualizar uma spec.
---

# Da ideia à spec

**Perguntas primeiro, spec depois, código só depois da spec.** As ideias vêm
escritas à pressa ou por ditado, com gralhas, e a interpretação óbvia é muitas
vezes a errada. Uma spec escrita a partir de uma suposição parece decidida e
não foi — e depois alguém implementa-a.

Perguntas em escolha múltipla, agrupadas sempre que der — é preferência dele,
e uma pergunta de cada vez transforma dez minutos numa hora.

## Que regime (spec 040)

Pelo guia `issues.md` do plugin: repo **sem** `docs/EM-CURSO.md` nem `docs/ideias.md` → as ideias
são issues `ideia` (esta secção); repo **com** ele → ainda é o `docs/ideias.md`
(o resto desta skill, «Regime dos ficheiros»). O método é o mesmo: perguntas
primeiro, spec depois.

### Regime das issues

- **Triagem.** Uma captura entra como `ideia`, sem tipo. Se é um **bug**, troca-se
  `ideia` por `bug` e segue-se o `/metodo:depurar`; se é uma **pergunta**,
  troca-se por `pergunta`, responde-se num comentário e fecha-se (`completed`).
- **Sobe a spec.** A issue perde `ideia` e ganha `spec` e `vez:minha`; o corpo
  passa a ligar para `docs/features/NNN-*.md` (a spec não se repete na issue).
  Cria-se uma sub-issue `us` por User Story (`issue_write` com
  `parent_issue_number`), com o título da US e a ligação à secção dela na
  spec. Isto substitui os passos 5 e 6 abaixo: não há linha a tirar do
  `ideias.md` nem a pôr no EM-CURSO. A spec vai no commit `docs:` de sempre,
  e a PR dela leva `Closes #<issue>` só se a spec for tudo o que a issue pedia
  (senão a issue fica, é ela que acompanha as US).
- **Descartada** (decisão dele): fecha como `not_planned`, com um comentário
  que diz o motivo e a data. Não se risca nada.
- **Adiada**: perde `ideia` e ganha a label de vez certa, com o motivo num
  comentário.
- **Varrer**: percorrer as issues `ideia` abertas (`list_issues`, `labels:
  ["ideia"]`, `state: OPEN`, `orderBy: CREATED_AT`, `direction: ASC`, com
  `fields` sem `body`), da mais antiga para a mais recente, sem saltar
  nenhuma; o corpo lê-se na que se está a trabalhar. Os destinos são os
  mesmos de «Varrer», acima, com as ações desta lista.
- **Anexos órfãos**: um ficheiro de `docs/ideias/` é órfão quando nenhuma issue
  aberta liga para ele — **qualquer label**: uma ideia que subiu a spec já não
  é `ideia` e continua a ligar os anexos. Lêem-se os corpos de **todas** as
  issues abertas (`list_issues` com `state: OPEN`, a paginar até ao fim) para
  um JSON no scratchpad e corre-se
  `python3 <plugin>/hooks/ideias.py orfaos --corpos <ficheiro> --apagar`
  (recusa uma lista vazia); o que saiu vai no commit `docs:` da spec, ou num
  próprio, e diz-se quantos.

### Regime dos ficheiros (repos ainda não migrados)

Tudo o que vem a seguir, até ao fim, descreve-o. As «Ideias para complementar»
da spec e a escrita da spec valem nos dois regimes.

## Desenvolver uma ideia

0. **Primeiro, pull** (`git fetch` e `git pull --ff-only`), mesmo que o hook
   de arranque já o tenha feito: uma spec escrita contra docs velhos contradiz
   o que outra sessão acabou de mergear.
1. Procurar em `docs/features/00X-*.md` uma feature relacionada.
   - Existe: é essa que se detalha.
   - Não existe: novo `docs/features/00X-nome.md`, com o próximo número livre
     (acima do maior em `origin/main` **e** nas branches remotas: `git fetch`
     e `git ls-tree --name-only origin/<branch> docs/features/` para cada
     `origin/*`, não só o `ls docs/features/` local) e a estrutura das que já
     existem. Numa sessão lançada o número escolhe-se assim, sem reserva (spec
     047).
2. Antes de escrever, perguntar o que for preciso para perceber o que ele
   quer: fluxo, dados, quem acede, casos limite. Não assumir.
   **De que depende** decide-se aqui, como o resto (spec 034): se a spec
   assenta em código de uma spec ainda por implementar, ou de uma PR aberta,
   propõe-se essa dependência e ele confirma. Sem nada disso, é «nenhuma».
   **Modo e merge** (spec 042): na pasta desta skill, `../../escolhas.py faltam
   modo merge` diz o que não tem valor. Nada fica decidido para sempre (decisão
   dele, 2026-12-01): o global não guarda `modo`, `merge` nem `ronda`; escolhem-se
   uma vez no `/metodo:lancador`, em cada lançamento. Numa sessão **aberta à
   mão**, sem a linha `Modo: …` no prompt, pergunta-se uma vez, como abaixo.
   - Faltam: as duas perguntas vão na **primeira ronda** de perguntas sobre a
     ideia, em escolha múltipla, **no fim da ronda**. Escrevem-se no chat antes
     do seletor (spec 025; ver «Perguntas a ele» no `/metodo:pr`):
     1. «Depois da spec: (a) paro e pergunto se implemento [ciclo]; (b) faço
        tudo: spec, implementação e PR, nesta sessão [seguido].»
     2. «Merge: (a) automático quando a CI passar, se não houver preview nem
        segurança em causa; (b) faço tu.»
     A sugestão do merge segue a resposta à anterior: seguido → automático;
     ciclo → dele.
   - Guarda-se «só esta sessão» (a sugerida): `escolhas.py guardar modo <v>
     --so-sessao` e o mesmo para `merge`. Daí em diante passa-se `--sessao
     modo=<v> --sessao merge=<v>` às chamadas que leem valores (`valor`,
     `linha`, `efetivo`, `faltam`, `listar`). Não há
     pergunta à parte de onde guardar; só se ele quiser fixar no repo ou no
     global (skill `escolhas`).
   - Com valor de qualquer nível, não pergunta: diz numa linha, com a origem,
     juntando `escolhas.py linha modo` e `escolhas.py linha merge`: «Modo:
     seguido, do repo · Merge: automático, da sessão».
   - Ele pode mudar a meio («afinal para na spec»): vale a última palavra
     dele, para esta sessão, e a sessão volta a dizer a linha «Modo: …».
   - Uma sessão lançada com o modo no prompt («Modo: seguido · Merge:
     automático · Ronda: não», vindo do `/metodo:lancador`, que o leva em
     todas as sessões) não pergunta: é o nível sessão, escolhido por ele uma
     vez no lançamento, e **nunca** se volta a perguntar o modo, o merge nem a
     ronda. Com `Modo: seguido` segue a secção «Modo seguido» (e a condição
     dela); com `Modo: ciclo` **não oferece o seguido nem pergunta o merge**:
     para na spec. Só uma chave que a linha não traz (sem valor em lado nenhum)
     se pergunta.
3. Se a feature já tem "Ideias para complementar", perguntar por cada uma que
   toque no que se está a fazer: (a) entra já como User Story, (b) fica para
   depois (mantém-se na lista), ou (c) descarta-se.
4. Só com respostas suficientes, escrever ou atualizar a spec:
   - Logo a seguir ao parágrafo de origem, **sempre**, a linha das
     dependências: `**Depende de:** 030, 031.` ou `**Depende de:** nenhuma.`
     Uma feature de outro repo leva o repo à frente (`taskmanager 030`).
     «nenhuma» escreve-se: distingue «não depende» de «ninguém pensou
     nisso», e é desta linha que o `/metodo:lancador` tira a ordem. Uma spec
     que já existe e não tem a linha ganha-a no commit em que se atualiza.
   - **Ronda noturna** (spec 028): ao escrever ou atualizar uma spec,
     decide-se se fica autorizada para a ronda (o `claude -p` do servidor
     implementa sozinho uma US por noite desta spec, deixando uma PR em
     draft). Lê-se a escolha `ronda` (`escolhas.py efetivo ronda`, ou a linha
     `Ronda:` do prompt, que ganha): com `nao`, escreve `**Ronda:** não.` sem
     perguntar; com `sim`, escreve `**Ronda:** sim.` sem perguntar (foi ele que
     o guardou); com `perguntar` ou sem valor, **pergunta**, como sempre. A
     linha escreve-se a seguir à do «Depende de». Nunca se põe `sim` sem ele
     o ter dito (a pergunta ou a escolha); sem resposta, `não`. Numa spec que
     já tem a linha, não se muda sem ele pedir.
   - User Stories numeradas com Acceptance Criteria verificáveis.
   - "Decisões tomadas", com o porquê de cada escolha.
   - Assumir que as User Stories vão ter ferramentas MCP e dizê-lo na spec
     (ver `/metodo:mcp`).
5. Tirar a ideia de `docs/ideias.md` quando passa a ter spec — ou, se o
   cabeçalho do `ideias.md` do repo disser que o ponto fica com a referência
   à spec, atualizá-lo em vez de o remover.
   Os anexos dela (`docs/ideias/`) apagam-se no mesmo commit; se a linha
   fica, perde o parêntese dos anexos (ver «Anexos» abaixo).
6. **A spec entra em "Specs por implementar"** do `docs/EM-CURSO.md`, com as
   User Stories que faltam (formato em `/metodo:em-curso`). Spec nova: linha
   nova. Spec existente que ganha User Stories: a linha dela passa a contar
   as novas e o total novo — ou volta a existir, se a spec estava toda
   implementada.
7. A spec vai num commit próprio (`docs:`), separado da implementação, com a
   linha do EM-CURSO e a saída do `ideias.md` no mesmo commit. Numa sessão de
   nuvem, antes desse commit, a branch ganha nome com sentido (spec 049):
   na raiz do repo, `python3 <plugin>/branch.py renomear --tipo <docs, ou feat em seguido>
   --resumo "<a ideia, curta>"`, como no `/metodo:us` («Antes do código»).
8. Antes desse commit, apagar os anexos órfãos (ver «Anexos») e dizer
   quantos saíram.

Com `modo: seguido`, os passos depois da spec são os da secção «Modo seguido».

### Modo seguido

Com `modo: seguido`, a sessão vai da resposta à entrega, sem parar na spec,
**mas só se as perguntas sobre a ideia foram respondidas POR ELE** (decisão dele,
2026-12-01). Se a sessão avançou com opções recomendadas sem resposta dele
(decisões provisórias; acontece quando ele não está), **pára na spec**: entrega a
spec (a PR de docs, ou o lote do `/metodo:lancador`), lista as «Decisões
provisórias, a rever por ti» e diz que implementa quando ele as confirmar.
Uma sessão que pára à espera dele (perguntas por responder ou decisões
provisórias) põe cada pergunta num comentário da issue do item e passa-a a
`vez:tua`: a pergunta fica no quadro e a sessão pode ser arquivada (spec 054). O
lançador sabe-o e di-lo no resumo.

«decide tu» (spec 059) é uma resposta dele: não trava o modo seguido, mas a
decisão fica listada em «Decisões provisórias, a rever por ti».

1. A spec escreve-se como acima (passos 4 a 8) e vai no seu commit `docs:`,
   na branch da sessão. Não há PR de docs à parte.
2. Na mesma branch, cada US sai pelo `/metodo:us`: teste primeiro e um commit
   por US com `Changelog:`. Se a sessão não é Sonnet, o código sai pelo
   sub-agente Sonnet (secção «Quem escreve o código» do `/metodo:us`), salvo
   se `escolhas.py efetivo modelo-implementacao` disser `o-da-conversa`.
3. A linha em «Specs por implementar» só entra se ficarem US por fazer. Com
   tudo feito não entra, e o commit `docs:` da spec e o da última US deixam o
   quadro como estava. No regime das issues, as sub-issues fecham pelo
   `Closes #` da PR única.
4. Uma pergunta a meio (o código diverge de `docs/`, uma decisão que a spec
   não cobre) para a sessão e vai a ele. `seguido` não dá licença para
   decidir por ele.
5. Uma US que não dá para fazer nesta sessão (outro repo, uma ação dele, o
   servidor numa sessão na nuvem) fica por fazer. A PR diz qual e porquê, e a
   linha da spec entra no quadro só com essa.
6. Antes da entrega, corre o `/metodo:pr` inteiro. **Entrega:** numa sessão
   lançada com lote (`--lote` no prompt, `pr: unica`) a sessão **não abre PR**:
   um push da branch e o resumo ao lançador, como o `/metodo:pr` diz («Sessão
   de um lote»). Fora de lote abre-se **uma** PR, com o título da feature, a
   descrição normal do `/metodo:pr` e a linha «Merge» do `/metodo:pr`.

Com `modo: ciclo` (ou sem valor), a sessão para depois da spec, como sempre. A
spec sai numa PR de docs; numa sessão lançada **com lote** (`--lote` no prompt),
a branch entrega-se ao lançador em vez de abrir PR própria (`/metodo:pr`, «Sessão
de um lote»), salvo se o lançador não a pôs em lote (só ideias em `ciclo`, sem
código para juntar: aí a PR de docs é a entrega).

### "Ideias para complementar" nunca fica vazia

A lista roda: perde as ideias que sobem a User Story e ganha as que surgem na
conversa — coisas que ele mencionou de passagem, ou que foram sugeridas e ele
aceitou. As que ficaram fora do âmbito desta ronda continuam lá.

## Resposta

O que ele lê no fim, pelo guia `escrita.md` do plugin (que não se repete aqui): até 10 linhas, fora as listas que ele tem de percorrer.

- 1.ª linha: o resultado (`Spec 031 — maneira de falar: escrita`, ou `Faltam 2 respostas tuas`).
- **Espera por ti**: aprovar a spec (link do commit ou da PR) ou as decisões em aberto.
- **A seguir**: `/metodo:us` quando ele mandar implementar.

## Varrer `docs/ideias.md`

Quando o pedido é limpar a lista toda, e não uma ideia escolhida:

1. Ler a ideia em bruto e propor uma interpretação clara, em português
   correto.
2. Identificar a feature relacionada, ou concluir que é precisa uma nova.
3. Fazer as perguntas **sobre essa ideia** antes de passar à seguinte. Se
   diverge do que está documentado ou implementado, parar e perguntar qual
   das versões vale (nunca alinhar uma com a outra em silêncio).
4. Só depois da resposta, decidir o destino:
   - (a) fica em "Ideias para complementar" da feature;
   - (b) sobe já a User Story (segue "Desenvolver uma ideia", com a linha
     em "Specs por implementar");
   - (c) é adiada — entra no `docs/EM-CURSO.md` com o motivo;
   - (d) é descartada, por decisão dele.
5. Passar à seguinte, sem saltar nenhuma, até à última.
6. No fim, atualizar `docs/ideias.md`: sai o que já tem destino, fica o que
   não se trabalhou.
   Os anexos seguem o destino da ideia (ver «Anexos»), e os órfãos apagam-se
   no mesmo commit — dizendo quantos saíram.

## Descartar é decisão dele

Não se apaga uma ideia — em `docs/ideias.md` ou em "Ideias para complementar"
— por iniciativa do Claude. Numa triagem, propor "descartar" é útil, porque
reduz as opções; apagar sem ele mandar é tirar da mesa uma coisa que não é
nossa.

Quando ele descarta, risca-se com `~~...~~` e escreve-se o motivo e a data,
como já se faz com as que sobem a User Story. Os anexos dela apagam-se e o
parêntese dos anexos sai da linha riscada.

## Formato do `docs/ideias.md`

O ideiasextension só vê uma ideia se a linha seguir este formato
(`n8n/ideias.js` no repo dele). Uma linha fora dele fica invisível na lista e
nas contagens. Quem acrescenta, tira ou risca uma ideia — esta skill, o
`/metodo:licao`, o `/metodo:pr`, o `/metodo:lancador` ou outra — segue isto:

```
- [2026-11-08] texto da ideia, numa linha só ([imagem 1](ideias/2026-11-08-134627-1.webp), [vídeo 2](ideias/2026-11-08-134627-2.mp4))
```

- `- [AAAA-MM-DD] ` no início da linha, sem indentação, com uma data real.
- O texto todo nessa linha. Uma continuação indentada na linha de baixo não
  entra na ideia.
- Os anexos no fim, entre parênteses, separados por `, `, cada um
  `[rótulo](ideias/<nome>)`. Uma ligação a `ideias/` noutro sítio da linha
  não conta como anexo.
- Riscada: `- ~~[data] texto~~` ou `- [data] ~~texto~~`.
- Uma ligação a `features/…` na linha conta como «já tem spec» e tira-a das
  por trabalhar.

O hook `ideias.py hook` do plugin valida as linhas novas a cada
`Write`/`Edit` do ficheiro e diz o que corrigir. O `/metodo:fecho` valida o
ficheiro todo com `ideias.py validar`.

### Anexos

Os ficheiros vivem em `docs/ideias/` e seguem a ideia:

- **Sobe a spec** — apagam-se, no commit `docs:` da spec. Se a linha fica
  (com a referência à spec), perde o parêntese dos anexos.
- **Descartada** — apagam-se, e o parêntese sai da linha riscada.
- **Adiada para o `docs/EM-CURSO.md`** — a ligação `ideias/<nome>` passa
  para a entrada do quadro (resolve da mesma pasta) e os ficheiros ficam.

**Órfão** é um ficheiro de `docs/ideias/` a que nenhum `.md` dentro de
`docs/` aponta. Encontra-se com o script do plugin, corrido **dentro do repo
das ideias** (é a pasta onde se corre que diz qual é o repo). `<plugin>` é a
pasta dois níveis acima desta skill (`<pasta desta skill>/../..`):

```
python3 <plugin>/hooks/ideias.py orfaos          # lista-os, um por linha
python3 <plugin>/hooks/ideias.py orfaos --apagar # apaga-os (git rm)
```

No fim de cada `/metodo:ideia` corre-se com `--apagar`, sem perguntar — um
órfão não tem linha a que pertença — e o que saiu vai no commit `docs:`.

## O que não se faz aqui

- Com `modo: ciclo` (ou sem valor), não se implementa: a spec é o produto; o
  código é outra conversa. Em `seguido`, a implementação segue nesta sessão
  (ver «Modo seguido»).
- Não se inventam features que ele não pediu, nem se alarga o âmbito "já
  agora".
