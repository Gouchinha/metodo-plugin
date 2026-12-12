---
name: lancador
description: Tornar a sessão num lançador — propõe uma sessão nova para cada pendente que é a vez do Claude (issues `vez:minha`, ou o docs/EM-CURSO.md), para cada spec por implementar e para cada ideia por trabalhar (issues `ideia`, ou o docs/ideias.md), e reserva o que lança com a label `em-curso`; pergunta uma só vez, em cada lançamento, o modo (seguido ou ciclo), o merge (dele ou automático) e a ronda; lança as que ele escolher, cada uma no modelo que a regra pede (o prompt sai do `lancar.py`) e só depois de fundir a feature de que depende; com `pr: unica` toda a sessão que escreve código entrega a branch ao lançador, que junta por lote do mesmo repo (até 4), verifica por inteiro e abre uma só PR; diz-lhe pelo nome que sessões esperam por ele; a meio, ele pode pedir «lança mais isto». Corre no servidor ou numa sessão de nuvem; na raiz ~/repos do servidor faz isto para todos os repos. Usar quando ele pedir um lançador, para lançar sessões para os pendentes ou ideias, ou chamar /metodo:lancador.
---

# Lançador de sessões

> **Outro agente:** sem `create_session` nem `AskUserQuestion`, não lanças sessões: escreve o prompt de cada uma (com o `lancar.py`) e entrega-o a ele para as abrir; pergunta no chat, numerada.

Uma ideia por sessão sai mais barata do que várias numa sessão longa: o
contexto de uma não pesa nas outras. O lançador só serve para isso — escolher
e lançar. Depois de lançar, o que lhe resta é lançar os que esperavam por
outra feature quando ela funde (passo 6), juntar os lotes numa só PR (passo
7), lançar o que ele pedir a meio (passo 8), dizer-lhe que sessões esperam por
ele («À tua espera», passo 5), e o `/metodo:pendentes` e o `/metodo:fecho`, que
o acompanham.

Pedido dele, 2026-10-09.

Se a sessão já fez outro trabalho antes do pedido, avisar uma vez que o
lançador devia ser uma sessão nova (o contexto dela vai para nada). Se ele
quiser continuar, continua-se.

## Onde corre o lançador: no servidor ou na nuvem

O lançador é uma sessão como as outras e pode estar nos dois sítios. O que
muda é o que ela vê:

- **A lista de itens não precisa dos repos em disco.** No regime das issues
  vem da API: o MCP do GitHub (`mcp__github__list_issues`, `search_issues`) ou
  `gh api "repos/<dono>/<repo>/issues?state=open&labels=<label>"`. Na nuvem o
  `gh issue` e o `gh pr` são recusados; o `gh api` (REST) e o MCP funcionam.
- **Os repos que lista.** No servidor, todos os da raiz `~/repos` (ou o do
  repo onde está). Na nuvem não há `~/repos` e o contentor só tem o(s) repo(s)
  com que a sessão arrancou: lista o repo da sessão (`git remote get-url
  origin`) e, se tem o MCP do GitHub (chega a todos os repos da conta) ou o
  `gh api` com acesso, também os outros repos do método (os que ele nomear ao
  pedir o lançador, ou os que o `list_repos` mostra e que respondem às labels
  do método, `vez:minha`, `ideia`, `spec`). **Um repo a que não chega diz-se
  numa linha** (`taskmanager: sem acesso daqui, não o vi`), nunca se omite
  calado.
- **Repo ainda no regime dos ficheiros** (`docs/EM-CURSO.md`): lê-se do
  clone, e na nuvem só há o do repo da sessão; nos outros, pela API
  (`gh api repos/<dono>/<repo>/contents/docs/EM-CURSO.md -H "Accept:
  application/vnd.github.raw"`).
- **A folga** (passo 3) só aparece quando diz alguma coisa; na nuvem, só as
  sessões ativas no servidor e o teto, e só com itens para o servidor (o load
  e a fila são do servidor).
- **Juntar um lote** (passo 7) precisa do clone do repo do lote: o da sessão,
  ou acrescenta-se com `mcp__claude-code-remote__add_repo` (`access: "push"`),
  que diz como o clonar, e `register_repo_root` depois de clonar. **Nunca
  `git clone` por URL simples**: falha sem credenciais.
- **Lançar** é igual: `create_session`, `list_sessions`, `send_message`,
  `subscribe_pr_activity` e `send_later` existem nos dois. Um lançador de
  nuvem que manda um item para o servidor passa sempre o `environment_id` do
  `bridge` do repo (sem ele, a sessão herdava o ambiente `nuvem`).
- **As sessões lançadas na nuvem têm o plugin** (o setup script do ambiente
  `nuvem` instala-o, issue 156): as skills `/metodo:*` e os hooks funcionam lá.

Em tudo o que se segue, «worktree no servidor» e «clone do contentor na nuvem»
são a mesma coisa vista de dois sítios.

## 1. O nome primeiro

Correr `python3 <plugin>/hooks/estado-da-sessao.py --lancador` (a partir da
pasta desta skill: `../../hooks/estado-da-sessao.py`), sozinho no comando. O
hook do estado troca o nome desta sessão de `SKILL` para `SKILL LANÇADOR`
(ou `REPOS LANÇADOR`, `MONEY 2 LANÇADOR`…) e liberta o nome que ela tinha:
num lançador `SKILL`, a primeira sessão lançada fica `SKILL`, as outras
`SKILL 2`, `SKILL 3`… Na app, segue o pedido que o hook devolve para mudar o
título. Na nuvem, se o hook não tiver nome guardado (contentor novo), o pedido
manda pôr « LANÇADOR» ao título que lá está e guardá-lo (o hook guarda o nome a partir do `set_session_title`).
Num contentor novo da nuvem, o hook volta a mandar esse pedido sozinho, uma vez, à
primeira mensagem dele (spec 057): não é preciso correr o `--lancador` outra vez.

O hook dos nomes lê a reserva, por isso o nome fica livre logo. Mas um
`nome-da-sessao.py` anterior a 2026-10-09 lia o título do registo, que só
muda na mensagem seguinte dele — por isso, e porque ele tem de escolher,
**nunca se lança na mesma resposta** em que se correu o `--lancador`:
lança-se depois de ele escolher os itens (passo 3).

## 2. Pull e o que há para lançar

Como no `/metodo:pendentes` (pull primeiro, cruzar com o git), mas só entram:

- do `docs/EM-CURSO.md`, a secção **"É a minha vez"** (o que espera pelo
  Claude; "É a tua vez" e "Por confirmar no terreno" são dele e ficam de
  fora) e **"Specs por implementar"**, um item por spec com as US que faltam
  (`[SKILL] implementar 007 — … (faltam US1–US3)`);
- do `docs/ideias.md`, as ideias **por trabalhar**.

**Repo sem `docs/EM-CURSO.md` nem `docs/ideias.md` (spec 040, guia `issues.md`)**: a lista vem das
issues abertas, com `list_issues` por label e sem `body`: `vez:minha`,
as sub-issues `us` abertas agrupadas por `spec` (`[SKILL] implementar 007 — … (faltam US1–US3)`)
e as `ideia`. **`vez:servidor`** (spec 045): um lançador no servidor
propõe-nas como as `vez:minha`, sempre para o servidor.

**Os pendentes dele** (spec 061): `vez:tua`, `vez:app` e `vez:terreno` (e, na
nuvem, `vez:servidor`) não entram na lista de lançamento, mas aparecem por
baixo dela, no bloco «Os teus pendentes». Lê as issues abertas dessas labels
(`list_issues` por label, sem `body`; o `depende` sai da linha `Depende de: #N`
do corpo, quando lida) e passa-as a `python3 ../../lancar.py dele --dados
<ficheiro> --ambiente <nuvem|servidor> [--item-despachar N]`; o `--item-despachar`
é o número que o item «Despachar pendentes» tem na lista (sem ele, a linha final não sai).

Quando há pendentes dele que dão daqui (todos menos `vez:servidor` na nuvem), a
lista leva um item a mais, **sempre o último**:
`N. «Despachar pendentes» — os teus K pendentes, um a um — Sonnet · nuvem · custo baixo · tempo curto`
(K são os que dão daqui; as estimativas vêm de `lancar.py estimativa --tipo
despachar`). Esse N é o `--item-despachar` do `dele`. Lança-se como os outros,
com o «sim» à lista. Só há uma destas sessões de cada vez: se já há uma
«Despachar pendentes» viva (`list_sessions`, `mine: true`, não arquivada), o
lançador não propõe outra e diz numa linha que já está a correr.

**Ordem da lista** (spec 061): primeiro o que desbloqueia outras coisas (as
dependências, abaixo, incluindo a linha `Depende de: #N` do corpo de uma
issue); depois, por grupo, as specs por implementar, a seguir `vez:minha` e
bugs, a seguir as ideias; dentro do grupo, a mais antiga (`created_at`). Não
a faças à mão: passa os itens a `python3 ../../lancar.py ordem --dados
<ficheiro>` (a partir da pasta desta skill) com
`[{"id", "grupo": "spec|minha|bug|ideia", "criado", "depende": [ids]}]` e usa
a ordem que imprime. Sem labels de prioridade nem ordem à mão.

**Fica de fora o que tem a label `em-curso`**: outra sessão já o reservou. Se
uma tem `em-curso` mas nenhuma branch nem PR aberta, diz-se numa linha (reserva
esquecida) e fica de fora até ele decidir. O que parece já feito (commit ou PR
integrada que bate com a entrada) também não entra: diz-se numa linha no fim,
com a prova (triagem, abaixo). Na raiz `~/repos` faz-se para cada repo; na nuvem, para os repos a
que o lançador chega (acima).

### Triagem: o que já está feito ou não é preciso (spec 046)

Antes da lista, as issues candidatas `ideia`, `vez:minha` e `bug` (não as
`spec` nem as `us`: os `Refs #N` delas são trabalho a meio) passam pelo
script do plugin, a partir da pasta desta skill:

```
python3 ../../triagem.py --repo <dono/repo> --pasta <clone do repo> N [N ...]
```

O `--pasta` é o clone do repo das issues, já com o pull do passo 2 (sem ele, a
linha diz que os commits na main não foram vistos). Faz uma só listagem das
PRs do repo e lê os comentários de cada issue; só conta uma PR ou um commit que
a feche ou refira (`Closes`, `Fixes`, `Refs #N`) ou a tenha no título, e
devolve uma linha por issue:

- **parece feito** (uma PR fundida ou commits na `origin/main` que a citam):
  sai da lista e vai para uma linha à parte, «Parece feito, fica de fora»,
  com a prova (`#159 — PR #170 fundida; 3 commits na main`). Ele pode dizer
  «lança o #159 na mesma»;
- **não é preciso** (um comentário dele como «por agora está bom»): sai da
  lista e o lançador **propõe fechá-la** como `not_planned`, citando o
  comentário (`#158 — disseste «por agora está bom» (2026-11-30): fecho?`). Só
  fecha com o «sim» dele a essa proposta, com um comentário a dizer o motivo e
  a data;
- **limpo** ou **sem acesso ao GitHub**: entra na lista como antes.

### De que depende cada item (spec 034)

Uma feature que assenta noutra não arranca antes de a outra fundir: senão
implementa contra uma `main` que ainda não a tem, e depois são rebases e
retrabalho. Por isso, antes da lista, decide-se de que depende cada item:

- **spec por implementar** — a linha `**Depende de:** …` da spec (`nenhuma`
  quer dizer que não depende; `taskmanager 030` é uma feature de outro repo)
  e o README das fases, se o repo o tiver (`docs/features/README.md`, ou o que
  o `AGENTS.md` (ou `CLAUDE.md`) indicar): uma fase posterior depende das
  anteriores ainda por fundir. Se a linha e o README se contradizem, não
  ganha nenhum dos dois: pergunta-se (passo 3);
- **issue com `Depende de: #N` no corpo** (spec 045): por satisfazer enquanto
  a `#N` estiver aberta; lê-se o corpo só das issues que vão para a lista;
- **ideia ou pendente** — o texto dele: quando cita uma feature ainda por
  fundir ou diz que assenta noutra, ou quando reescreve a mesma spec ou
  skill que uma PR aberta está a mudar (`gh pr list` e os ficheiros de cada
  uma; na nuvem `gh api repos/<dono>/<repo>/pulls` e `…/pulls/<N>/files`).

Uma dependência está **satisfeita** quando a feature está toda na
`origin/main` (a spec já não tem linha em «Specs por implementar» e não há PR
aberta dela; no regime das issues, a issue `spec` está fechada). Senão está
**por satisfazer**, e guarda-se onde ela está: nesta lista (o número do item),
numa sessão a trabalhar (o nome), ou numa PR aberta (o número).

Nunca se assume em silêncio — pergunta-se (passo 3): uma spec **sem a linha
«Depende de»** (anterior à spec 034) não é «nenhuma» por omissão; um **ciclo**
(a 031 espera pela 032 e a 032 pela 031) não se resolve sozinho; a linha e o
README das fases contradizem-se; numa ideia ou pendente, há suspeita de
dependência mas o texto não a afirma.

## 3. A lista, e ele escolhe

### Primeiro, as perguntas de ordem

Os casos de dúvida do passo 2 perguntam-se **antes** da lista, para ela já
sair com a ordem certa. Vão em `AskUserQuestion`, agrupadas (até quatro por
chamada). Cada pergunta diz os dois itens pelo número, nome e sessão (spec
016) e dá estas opções: «031 espera pela 030», «lançar em paralelo», «juntar
na mesma sessão». Só as perguntas de ordem passam a escolha múltipla: a
escolha dos itens continua em texto (abaixo).

A resposta a uma spec sem «Depende de» vale para este lançamento e **não
muda a spec** — o lançador não escreve specs. Diz-se numa linha que a spec
ficou sem a linha, para se pôr com `/metodo:ideia`.

### A folga da máquina e da CI (spec 033, spec 050)

Por cima da lista, uma linha com a folga, para ele ver antes de escolher, **só
quando tem alguma coisa que mude a escolha**. Cada parte entra se, e só se,
diz algo. **Sem nada para dizer não há linha: nem `nuvem:` nem `servidor:`
sozinhos.** Com alguma parte, a linha fica por cima da lista, com o prefixo do
sítio (`servidor:` / `nuvem:`) e só as partes que se aplicam, separadas por `·`.

**No servidor**, com tudo a dizer alguma coisa:

`servidor: load 9.1 em 4 núcleos, acima do dobro · fila 2/2 a correr, 1 à
espera · 3 sessões ativas no servidor (teto 5) · CI do taskmanager: nível
Ubicloud · taskmanager: PR por feature, do repo`

**Na nuvem** não há load nem fila (o CPU do servidor não se mede daqui, e o
da nuvem é de cada sessão) nem nível da CI, por isso a linha diz só as
sessões ativas no servidor e o teto, que valem para os itens que forem para o
servidor (e a estratégia de PR, quando não vem do global):
`nuvem: 3 sessões ativas no servidor (teto 5)`.

- **sessões ativas no servidor e teto**: só aparecem se pelo menos um item da
  lista vai para o servidor (`· servidor`, por motivo fixo ou escolha). Num
  lançamento só de nuvem não aparecem. As sessões são as de `list_sessions`
  com `mine: true`, num ambiente `bridge`, com `status_bucket` `working`; as
  lançadas na nuvem (`anthropic_cloud`) **não contam**. Igual nos dois sítios.
  A regra do teto (lançar até lá, o resto `(à espera de vaga)`) não muda.
- **load** (`/proc/loadavg`, 1 min, e o `nproc`): só no servidor, e só aparece
  acima do dobro dos núcleos, com o aviso de que está acima do dobro. Abaixo
  não aparece.
- **fila** (os locks `/tmp/metodo-verificar-*.lock` tomados e os `fila.sh` à
  espera; vagas: metade dos núcleos, ou `METODO_VAGAS`): só no servidor, e só
  aparece com algum `fila.sh` à espera. Com vagas livres não aparece.
- **nível da CI**: só no servidor, e só para os repos da lista na Ubicloud
  (`ubicloud-*` no `RUNNER_LABELS`, lido de cada repo com `gh variable get
  RUNNER_LABELS`; spec 024: cada CI ali custa dinheiro, e a linha sugere os
  lotes). Um repo no GitHub (`ubuntu-latest`) não aparece. **Na nuvem não se
  tenta ler a variável**: o proxy recusa `actions/variables`, e a linha omite o
  nível da CI.
- **estratégia de PR** (spec 038): só num repo cujo valor não vem do global
  (do repo ou da sessão), com a origem: `taskmanager: PR por feature, do
  repo`. Vinda do global não aparece, e sem valor em lado nenhum
  (`por-feature (sem valor: como hoje)`) conta como o global: também não
  aparece. Só aparece um valor que vem do repo ou da sessão.

**As linhas que não são de folga não mudam**: `<repo>: sem acesso daqui, não o
vi`, a de um repo sem PR única (CI no `push` de qualquer branch) e a das
escolhas que faltam saem sempre que se aplicam, com ou sem linha de folga.

**Uma lista sem linha nenhuma**: um lançamento só de nuvem, com a estratégia
de PR vinda do global, abre direto na lista, sem nem `servidor:` nem `nuvem:`:

```
Lançar (2 itens):
1. «Ordem das features» — implementar 031 — Sonnet · nuvem · custo médio · tempo médio
2. «Títulos das lançadas» — corrigir os títulos — Sonnet · nuvem · custo baixo · tempo curto
```

**Os teus pendentes** (spec 061) vêm logo por baixo da lista, tal como o
`lancar.py dele` os imprime (nada, se não houver nenhum). As linhas deles são
`- #163 — título`, nunca numeradas: não são itens da lista nem se lançam, e o
«sim» à lista não os toca.

```
Os teus pendentes (3):

É a tua vez:
- #147 — Decidir o nome da feature

Por testar no terreno — só se fecham depois de testares:
- #153 — Testar o login no telemóvel

Passos de servidor — não dá daqui: só num lançador no servidor:
- #170 — Passar o deploy à mão
```

**O teto é de 5 sessões no servidor** (o número dele, 2026-11-29; vale também
a partir de um lançador de nuvem): lança-se na mesma resposta até lá chegar. O
que passa fica na lista marcado `(à espera de vaga)` e é lançado quando uma
sessão do servidor deixa de estar `working` (passo 6). **O load não trava**:
quem segura o CPU é a fila da verificação (`fila.sh`); com o load acima do
dobro dos núcleos a linha avisa e ele decide. Ele muda o teto ao responder
(`teto 8`); vale para este lançador.

### As escolhas do método (spec 038)

Antes da lista, lê-se o que ele já escolheu (skill `escolhas`;
`<plugin>/escolhas.py`, a partir desta pasta `../../escolhas.py`). Só se
pergunta o que falta e não decide um motivo fixo (skill `escolhas`, «Perguntar»:
uma só ronda, e guarda-se o que ele responder).

- **Ambiente** (`ambiente`: servidor | nuvem). Por item, `escolhas.py ambiente
  [--motivo <motivo>]`, e a linha que ele escreve é a que entra no resumo:
  - um **motivo fixo da spec 035** (precisa do Docker ou do servidor:
    `--motivo docker|servidor`; sem ambiente `nuvem` no `list_environments`:
    `--motivo sem-nuvem`) manda sempre: o item vai para o servidor, seja qual
    for o valor guardado, e a linha diz o motivo. **Os previews já não são
    motivo** (abaixo, «Preview»);
  - **sem motivo fixo**, o valor guardado (sessão, variável, repo ou global)
    substitui o «na dúvida, nuvem». **A sugestão da lista conta como nível
    «sessão»** (`--sessao ambiente=<valor>`) e não se guarda; o que ele
    corrigiu ganha. Sem valor em lado nenhum, vale o «na dúvida, nuvem».
- **Preview** (`preview`: sim | nao, sem valor de fábrica) decide se a PR final
  do item leva a label `preview`. Por item, com `escolhas.py efetivo preview`
  na pasta do repo (na nuvem, no clone da sessão; para os outros repos, sem
  pasta). **Sem valor, sugere `sim` em repos que declaram previews e `nao` nos
  outros**: um repo declara previews quando tem `previews.json` na
  `origin/main`, com `tipo` que não é `nenhum` nem `workers` (na nuvem, `gh api
  repos/<dono>/<repo>/contents/previews.json`), ou é um dos repos do
  `previews/legado.json`. Um valor guardado ou dito na lista ganha.
- **Estratégia de PR** (`pr`: por-feature | unica). Lê-se uma vez por repo,
  com `escolhas.py efetivo pr` (corrido na pasta do repo, para ler o
  `docs/escolhas.md` dele), e só entra na linha da folga num repo cujo valor
  não vem do global, com a origem. `por-feature (sem valor: como hoje)` conta
  como o global: não aparece; só aparece um valor do repo ou da sessão. A parte
  escreve-se `<repo>: PR <valor>, do <origem>` (ex. `taskmanager: PR por
  feature, do repo`), com a origem tirada de `escolhas.py linha pr` («Estratégia
  de PR: unica, do repo»); não se cola a saída do `escolhas.py linha pr` tal e
  qual, porque não diz o repo (ver «A folga da máquina e da CI»):
  - **`por-feature`**, ou sem valor (`por-feature (sem valor: como hoje)`): o
    lançador faz o que sempre fez, uma PR por feature (cada sessão abre a
    sua), e nada do que está abaixo, em «Lotes», muda;
  - **`unica`**: liga os lotes da spec 037, **para toda a sessão que escreve
    código** (abaixo, «Lotes»). O branch de integração não entra no prompt de
    cada sessão por causa desta escolha: só as de lote levam `--lote`.

### Modo, merge e ronda: uma vez, em cada lançamento

Decisão dele, 2026-12-01 («em branco»). Não ficam decididos para sempre: o
global não guarda `modo`, `merge` nem `ronda`, e o lançador **não lê** valores
guardados deles nem os usa como sugestão. Pergunta-os, em branco, **uma só vez
por lançamento**, antes de lançar:

- **Junto com a lista.** A lista (texto, como abaixo) e, na mesma mensagem, as
  três perguntas escritas no chat no formato da spec 025 (numeradas, opções por
  letra, uma linha por opção, sem «recomendada»: é em branco); logo a seguir o
  seletor, **uma só chamada** de `AskUserQuestion` com as três (cada uma tem 2
  ou 3 opções):
  1. **Modo**: (a) `seguido` — a sessão vai da spec ao código e à entrega;
     (b) `ciclo` — a sessão para na spec.
  2. **Merge**: (a) `teu`; (b) `automático` quando a CI passar (se não houver
     preview nem segurança em causa, `/metodo:pr`).
  3. **Ronda**: (a) `não`; (b) `sim` — cada spec nova fica autorizada para a
     ronda noturna.
- **A resposta vale para o lançamento inteiro**, e as sessões lançadas
  **nunca** voltam a perguntar. Ele pode abrir exceções por item na mesma
  resposta: `3 ciclo`, `3 seguido`, `5 merge teu`, `5 merge automático`,
  `5 ronda sim`; os sufixos `3s` e `3c` (abaixo) continuam a valer. A exceção
  ganha à resposta geral. Depois de a ter, diz-se numa linha: «Modo: seguido ·
  Merge: teu · Ronda: não (escolhido agora, vale para este lançamento; o 3 em
  ciclo)».
- O `modo` só decide o que uma **ideia** faz depois da spec; numa spec por
  implementar, num bug ou num pendente a sessão implementa sempre. O `merge`
  vale para a PR da sessão (fora de lote) ou para a do lote (passo 7). A
  `ronda` vale para as specs que as ideias escrevem.
- **«Lança mais isto» a meio** (passo 8) reutiliza estas respostas sem voltar
  a perguntar, dizendo-as numa linha.
- Numa sessão aberta **à mão**, fora do lançador, a skill `ideia` pergunta uma
  vez, como antes: sem a linha `Modo: …` no prompt não há valor guardado.
- Um **modo `seguido` só passa ao código se ele respondeu às perguntas sobre a
  ideia** (secção «Modo seguido» da skill `ideia`): a sessão que avançou com
  opções recomendadas sem resposta dele pára na spec e lista as «Decisões
  provisórias, a rever por ti». O lançador sabe-o e di-lo no resumo (passo 5):
  as sessões em `seguido` que pararam na spec por esta razão, pelo nome.

### Lotes: uma PR e uma CI para várias sessões (spec 037)

Pedido dele, 2026-11-29, alargado a 2026-12-01. Cada sessão com a sua PR é uma
CI por feature, e mais uma por cada correção. Por isso, **com `pr: unica`, toda
a sessão lançada que escreve código entra num lote do seu repo e não abre PR**:
a ideia em `seguido`, a spec por implementar, o bug e o pendente entregam a
branch ao lançador (um push, resumo por `send_message`), e é o lançador que
junta, verifica e abre **uma só PR** por lote (passo 7). É uma proposta: ele
confirma ou corrige, e um item urgente pode sair sozinho.

**Só se propõem lotes num repo cuja estratégia de PR (`pr`, acima) é `unica`**;
com `por-feature` (ou sem valor) a lista fica como sempre, uma PR por sessão, e
o resto desta secção não se aplica.

- **Quem entra.** Todos os itens do mesmo repo que escrevem código, em lotes
  de **4 sessões, no máximo** (ele muda o tamanho ao responder). As **PRs só de
  docs** (as specs das ideias, em `ciclo`, ou em `seguido` que parem na spec)
  **também entram** no lote do repo em vez de abrirem PR própria. **Exceção:**
  um repo em que o lançamento só tem ideias em `ciclo`, sem código para
  juntar, não tem lote: a PR de docs de cada uma é a entrega, como sempre.
  Cada lote tem uma linha de cabeçalho (`Lote A — [SKILL] 3 sessões, uma PR`)
  e por baixo os itens numerados, como sempre.
- **Quantos lotes.** Não há linha com a contagem: o cabeçalho de cada lote já
  diz quantas sessões e que é uma PR. Com o lançamento todo no ar, ele vê UMA
  coisa por lote (passo 7): «Lote A pronto, CI verde: #N — funde».
- **Um lote aberto por repo** (spec 055). Um lançador pode ter vários lotes ao
  longo do tempo, mas em cada repo só **um está aberto**: o que o lançador está
  a juntar ou cuja PR ainda não fundiu. Lotes de repos diferentes correm em
  paralelo. As sessões do **lote seguinte** do mesmo repo arrancam já, cada uma
  na sua branch a partir da `origin/main`; só a **junção** e a PR esperam que o
  lote aberto funda (passo 7). A exceção é a de sempre: o que depende de código
  do lote aberto arranca só quando ele funde (`(espera pelo lote A)`). O
  cabeçalho diz o que espera: `Lote B — [SKILL] 2 sessões, uma PR (junta depois
  do lote A)`. Duas PRs de lote do mesmo repo ao mesmo tempo gastavam CIs que se
  invalidam uma à outra e resolviam os mesmos conflitos duas vezes.
- **As letras** seguem-se no lançador inteiro: A, B, C…, sem repetir, mesmo em
  repos diferentes e de um lançamento para o seguinte. «O lote C» é sempre o
  mesmo, nas mensagens, nos nomes das sessões (a letra vai no fim do título,
  pelo hook, spec 055) e nas PRs.
- **Lote de um só item** é um lote como os outros: o lançador junta-o, sobe a
  versão e abre a PR.
- **Dependências.** Uma feature que depende de outra que está na lista
  (como o passo 2 as lê) **não entra no lote dela**: vai para um lote
  seguinte, marcado `(espera pelo lote A)`, que só se lança depois de o lote
  A estar na `main` (passo 6). Uma dependência que já está numa PR ou
  sessão a trabalhar não é da lista: segue a regra do passo 2.
- **Repo sem PR única.** Lê-se o `on:` dos workflows do repo
  (`.github/workflows/*.yml`). Se a CI corre no `push` de qualquer branch (um
  `push:` sem `branches`, ou com outras além da `main`/`master`), um lote ali
  gastaria uma CI por branch: a lista diz-o numa linha e propõe PRs por
  feature, sem lotes. Com `push` só na `main` (o `claude-kit` e os
  managers), há lotes.
- **A que lote vai cada item** (spec 055). Na primeira lista e no «lança mais
  isto» (passo 8), as regras aplicam-se por esta ordem, e a primeira que decide
  ganha:
  1. **o que ele disser** («põe o 3 no lote A», «tira o 3 do lote») ganha
     sempre;
  2. **urgente** → fora de lote, com PR própria;
  3. **outro repo** → um lote desse repo (nunca se misturam repos);
  4. **depende** de um item de um lote → o lote seguinte desse repo,
     `(espera pelo lote X)`;
  5. **correção ao que um lote criou** → esse lote, se ainda não fundiu (com o
     custo, como no passo 8);
  6. **mesmos ficheiros** que um item de um lote que ainda não começou a juntar
     → esse lote: o conflito resolve-se uma vez, na junção;
  7. **o resto** enche o lote do repo que ainda não começou a juntar, até 4
     sessões; cheio, ou já a juntar, abre-se o lote seguinte.

  «Mesmos ficheiros» é um palpite pelo texto do item (as skills, os scripts ou
  os ecrãs que nomeia) e pelo que as sessões a correr já mudaram
  (`git diff --name-only origin/main...<branch>`); na dúvida não se aplica e
  cai na regra 7. Cada item novo diz na linha a regra que o decidiu:
  `· depende do lote A`, `· mesmos ficheiros que o 2`, `· junta-se ao lote A`,
  `· enche o lote B`, `· urgente`.
- **O que ele pode fazer ao responder:** mudar o tamanho de um lote, mover
  itens de um lote para outro, ou tirar um item do lote (`tira o 3 do lote`),
  que volta a ter PR própria. **Sem correção, valem os lotes propostos.**
  Uma sessão **já lançada** muda de lote sem ser relançada (spec 055): quando
  ele pede («põe o 3 no lote B», «tira o 3 do lote»), ou quando o lote dela
  fundiu antes de ela entregar, o lançador manda-lhe por `send_message` o que
  `python3 ../../lancar.py muda-lote --lote B --lancador <id deste lançador>
  [--branch-lote <branch>]` imprime (ou `--sem-lote`, para quem sai e passa a
  abrir a sua PR). O hook troca a letra no fim do nome dela. Os
  lotes aprovados aqui são os que o passo 6 lança depois, sem voltar a
  perguntar.
- **O teto e a CI.** Os itens de um lote contam um a um para o teto de
  sessões no servidor. Num repo na Ubicloud, onde cada CI custa dinheiro, é
  onde os lotes mais poupam. A PR só abre depois de a verificação completa ter
  passado sobre o conjunto, e a CI é a confirmação (passo 7).
- **Mais a meio, e PRs soltas.** Um lote aprovado não fecha a porta: «lança
  mais isto» entra em lotes novos, ou junta-se a um que corre (passo 8); e se
  já houver PRs soltas do mesmo lançamento, o lançador pode juntá-las à
  posteriori (passo 7).

### A lista

Uma feature citada pelo número leva também o nome e a sessão que a tem
(`015 — versão do plugin no arranque (SKILL 2)`): regra «Números no chat»
do hook de arranque, specs 016 e 052.

Uma lista numerada, uma linha por item, em linguagem de negócio, com o repo
na raiz (`[MONEY] …`), o nome que a sessão vai ter entre «» antes da descrição
e o modelo e o ambiente propostos no fim (`— Opus · nuvem`, ver passo 4):
`3. «Títulos das lançadas» — corrigir os títulos das sessões lançadas — Opus · nuvem`.
Ele pode corrigir o nome e o modelo ao responder; o que ele corrigiu ganha.

**O ambiente** (spec 035) vem logo a seguir ao modelo, separado por `·`: o
sugerido pela regra do passo 4 («Onde corre cada sessão») e pelo
`escolhas.py ambiente`: `3. «Ordem das features» — implementar 031 — Sonnet · nuvem`.
Um item que não pode ir para a nuvem sai com o motivo fixo, sempre um destes
três: `· servidor (Docker)`; `· servidor (mexe no servidor)` (deploy, runners,
systemd, `previews/instalar.sh`, túneis, ou um item da raiz `~/repos`);
`· servidor (sem ambiente nuvem)` (o `list_environments` não tem nenhum
ambiente chamado `nuvem`; cria-se como em «O ambiente `nuvem`», abaixo). Ele
corrige na mesma resposta em que escolhe os itens:
`<n> servidor` ou `<n> nuvem` para um item, `todas <ambiente>` (`todas nuvem`)
para todos; o que ele corrigiu ganha à sugestão. Se mandar para a nuvem um item
com motivo fixo, o lançador diz porque não dá (o motivo, numa linha) e mantém-no no servidor.

**O preview** vem no fim da linha, `· com preview`, nos itens cuja escolha
`preview` dá `sim`: `3. «Ordem das features» — implementar 031 — Sonnet · nuvem · com preview`.
Quer dizer que a PR final do item (a do lote, aberta pelo lançador; ou a da
sessão, fora de lote) leva a label `preview` (passo 4, «Preview»). Precisar de
preview **não manda o item para o servidor**. Ele liga e desliga por item na
mesma resposta: `3 preview`, `3 sem preview`, `todas preview`. Num lote, a PR
leva a label se algum item dele for «com preview».

**O custo e o tempo** vêm no fim da linha, depois do ambiente e do preview
(spec 050): `· custo <baixo|médio|alto> · tempo <curto|médio|longo>`, como em
`3. «Ordem das features» — implementar 031 — Sonnet · nuvem · custo médio · tempo médio`.
É uma escala grosseira, sem números: não inventa euros, tokens nem horas. O
tamanho do item (pequeno, médio, grande) dá o tempo; o custo é o mesmo
tamanho, um degrau acima se o modelo for Opus. A escala sai do
`lancar.py estimativa --tipo <pendente|ideia|bug|spec|despachar> [--us <n>] [--modo <ciclo|seguido>] --modelo <opus|sonnet|haiku>`,
um comando por item (`--us` é o número de US por fazer da spec; `--modo` é o
da ideia): o lançador não a calcula de cabeça. Uma ideia sem sufixo (`3s`/`3c`)
mostra na lista o intervalo, porque ele ainda não escolheu o modo (corre-se o
`lancar.py estimativa` sem `--modo`: `custo baixo a médio · tempo curto a
médio`); com sufixo, o do modo do sufixo. Depois da resposta dele, a
estimativa de cada item recalcula-se (novo `lancar.py estimativa`) sempre que o
modelo ou o modo do item mudou ou ficou decidido: a resposta geral do modo, a
exceção `3 seguido`/`3 ciclo`, o sufixo ou um modelo corrigido; e o resumo do
que se lançou leva o valor recalculado.

Por baixo do cabeçalho da lista, uma linha explica os sufixos, só para ideias
por especificar: `3s` lança a ideia 3 em `seguido` (a sessão faz a spec, a
implementação e a entrega), `3c` lança-a em `ciclo` (a sessão para na spec) e
`3` lança-a no modo que ele escolheu para o lançamento (acima). O sufixo ganha
à resposta geral; em itens que já são specs ou US, o sufixo não se aplica.

Com lotes, a lista agrupa-se por lote (acima): o cabeçalho do lote, e os
itens por baixo, numerados seguidos de um lote para o outro, para ele os
escolher pelo número. Um item fora de lote (urgente, de um repo sem PR única,
ou tirado por ele) vem depois dos lotes, à parte.

Um item com dependência por satisfazer leva no fim de onde ela está:
`· espera pela 030 (PR #120)`, `· espera pela 030 (item 2)` (está nesta lista
e vai ser lançada agora) ou `· espera pela 030 (SKILL 2)` (está numa sessão a
trabalhar). Os que podem arrancar já não levam nada. Se ele escolhe um item e
deixa de fora a dependência dele, que também não está numa sessão nem numa PR,
ninguém a vai fazer e o item ficava à espera para sempre: diz-se isso numa
linha, antes de lançar, e ele decide.

**O nome** (spec 041) é o que aparece na lista de sessões da app, com o estado
à frente: até 30 caracteres, em português e em linguagem de negócio (o que o
item faz, não o ficheiro em que mexe), sem repo — também na raiz —, sem número
de spec, sem emoji e sem `«` `»`. Dois itens da mesma lista não têm o mesmo
nome, nem o de uma sessão viva: os títulos das de `list_sessions` (`mine:
true`), do servidor e da nuvem, comparados sem o estado à frente (`🔨 US2/6`,
`🔵 PR aberto`…, nem o `⏩` ou `⏸` em que o título de uma ideia lançada pode acabar, o modo da spec 051) e sem diferenças de maiúsculas e acentos. Uma sessão de nuvem
não vê as reservas do servidor, por isso é aqui que o nome fica livre entre as
duas (spec 035). Ele responde com os números, ou "todas" (é a resposta por
omissão). Mesmo que ele já tenha dito "lança tudo" no pedido, mostra-se a
lista e espera-se pelo "sim" (passo 1). **É um guarda, não só uma regra**
(spec 046): o hook `guarda-sim-a-lista.py` recusa o `create_session` sem uma
resposta dele **depois da última lista** (uma mensagem com números, «todas»,
«sim» ou «lança», ou o mesmo em texto livre no seletor). Escolher modo, merge
ou ronda (ou outra opção do seletor) não conta: com essas respostas e sem a
escolha dos itens, pede-se a escolha e espera-se. O «sim» vale para os que
esperam (passo 6) até haver lista nova; o «lança mais isto» (passo 8) pede
outro. Por isso a lista sai sempre no formato `N. «nome» — …`: é por ele que o
hook a reconhece. **Esse formato é só para propor itens**: um ponto de situação
(o que corre, o que espera) usa outro, senão conta como lista nova e os que
esperam ficam presos à espera de outro «sim». Escolha em texto e não em
AskUserQuestion: uma lista de mais de quatro itens não cabe nas opções.

Se dois itens mexem claramente no mesmo código ou dependem um do outro,
sugerir juntá-los numa sessão só — juntar é decisão dele. Vale também para
dois itens em que um vai reescrever o que o outro escreve no mesmo ficheiro
central (passo 4, «Pontos de conflito»); se ele não juntar, entram com
`--conflito`.

## 4. Lançar

Lançam-se agora só os itens **sem dependência por satisfazer** (passo 2) e
até ao **teto de sessões no servidor** (passo 3); os que passam do teto
ficam `(à espera de vaga)`. Só os itens que vão para o servidor contam: os de nuvem não contam para o teto e
lançam-se logo (spec 035). Os que esperam ficam para o passo 6, mas as migrações deles
reservam-se já, no mesmo momento que as dos outros (abaixo).

### Onde corre cada sessão (spec 035)

A sugestão do ambiente de cada item (passo 3) segue esta regra, que
não depende do modelo: um item Opus e um Sonnet seguem a mesma.

**Servidor**, sempre, com o motivo fixo na linha: tudo o que é da raiz
`~/repos` (vários repos de uma vez; uma sessão de nuvem só tem um) → `mexe no
servidor`. O próprio lançador não é um item: pode estar no servidor ou na nuvem (acima) e segue as filhas de onde estiver;
o que precisa do Docker do servidor → `Docker`; deploy, ou o que mexe no
servidor em si (runners, systemd, `previews/instalar.sh`, túneis) → `mexe no
servidor`; sem nenhum ambiente chamado `nuvem` no `list_environments` →
`sem ambiente nuvem` (qualquer repo, e diz-se como criá-lo). Não se lança no
`Default`: não tem o setup script.

**Nuvem** para o resto: as ideias por especificar (`/metodo:ideia`), as
specs por implementar e os pendentes «É a minha vez» que não caem na lista
acima. Na dúvida, nuvem: tira carga ao servidor. **Precisar de preview não é
motivo para o servidor**: a PR leva a label `preview` e o servidor apanha-a
(«Preview», abaixo).

- Ex.: `[SKILL] corrigir o túnel do preview` → servidor (mexe no servidor).
- Ex.: `[MONEY] implementar 031 — ordem das features` → nuvem.

**O ambiente `nuvem`** (spec 035, US6, um só para todos os repos): um
ambiente pessoal chamado exatamente `nuvem`, criado com `create_environment`
(é ele quem aprova) ou nas definições. O setup script é o
`scripts/nuvem-setup.sh` do claude-kit, colado tal e qual (sem `REPO=`): prepara
cada repo git que lá estiver, instala o plugin, liga o PostgreSQL quando o repo
o usa, corre o `npm ci` quando há `package-lock.json` e, se um passo falhar,
avisa e segue. Um repo novo não precisa de ambiente próprio: entra pelo
`source_url`. Sem nenhum ambiente chamado `nuvem`, o lançador manda o item para
o servidor e diz como o criar.

### Pontos de conflito (spec 034)

Sessões em paralelo pisam-se em sítios previsíveis. Antes de lançar,
cruzam-se os itens que vão correr ao mesmo tempo — os lançados agora e os
que ainda trabalham (tag `lancado-por`, como no `/metodo:pendentes`) — com
estes pontos: as migrações da base de dados (o número da próxima), a
navegação e os menus, o `docs/EM-CURSO.md`, o `docs/ideias.md` e o
`docs/pages.md`, o mesmo `SKILL.md` ou outro ficheiro central, e a versão
(fora de lote cada sessão sobe-a no último commit, e um conflito só na versão
resolve-se ficando com a da `main` e voltando a subir com `versao.py subir`;
num lote ninguém lhe toca).

**Migrações:** num repo com migrações numeradas, reserva-se um número por
sessão que vá criar uma (livre acima do maior na `origin/main` e nas branches
remotas): vai em `--migracao`. Cada outro ponto em
comum vai em `--conflito "<a sessão com que o partilha e o que fazer>"` (ex.:
`"partilhas o lancador/SKILL.md com a sessão da 032: antes de dar a entrega
por pronta, faz rebase e mantém o que ela já mudou"`), no prompt de cada sessão
lançada agora e das que o passo 6 lançar depois. A versão não é ponto de
conflito de que se avise.

### As sessões

Uma sessão por item (ou grupo), com `mcp__claude-code-remote__create_session`,
todas na mesma resposta:

- **`model` pelo tipo de item** (spec 014), nunca omitido — sem ele a sessão
  herda o do lançador (Sonnet): ideia por especificar (`/metodo:ideia`) e bug
  (`/metodo:depurar`) → `claude-opus-5-5`; spec por implementar (`/metodo:us`)
  e pendente «É a minha vez» → `claude-sonnet-5-5`; item claramente mecânico
  que **não toca em código nem em testes** (subir a versão num `.json`,
  renomear num `.md`) → `claude-haiku-5-5`. Um item mecânico que mexe em
  código ou em testes vai para Sonnet: a guarda da spec 026
  (`hooks/so-sonnet-implementa.py`) nega edições a código fora do Sonnet. Em
  dúvida entre dois tipos, o mais caro só se o item obrigar a decidir algo;
  senão, o mais barato. Um modelo que ele corrigiu na lista ganha. Uma ideia
  lançada em `seguido` nasce no modelo das specs; a implementação segue a
  US3.2 da 042: o sub-agente Sonnet da 026, salvo
  `modelo-implementacao: o-da-conversa`.
- **`tags`: `lancado-por:<session_id deste lançador>`**. Lê-se o id antes
  de lançar, com `get_session` sem argumentos, e é esse valor que entra em
  todas as chamadas — nunca um espaço por preencher. É por esta tag que o
  `/metodo:pendentes` e o `/metodo:fecho` acham as sessões que ele lançou: a tag
  vive na API e não no disco do servidor, por isso
  acha-as pela tag, tanto as do servidor como as da nuvem.
- **Sem `title`**: o nome vai no prompt (a linha `Nome da sessão: «…»`). O hook
  dos nomes dá-lhes `SKILL`, `SKILL 2`… ao arrancar e reserva o nome; na
  primeira mensagem, o hook do estado lê a linha do nome e troca a reserva
  para ele (spec 041), e é a reserva que deixa o estado (💡, 🔨, 🔵, 📄…)
  aparecer à frente do nome. Com `title`, o hook dos nomes tratava-o como dado
  à mão e perdia-se o estado. Na nuvem o hook dos nomes não corre (é do
  servidor): o hook do estado cria a reserva, com o nome dessa linha (spec 035).
- **A branch, na nuvem** (spec 049): cada sessão de nuvem nasce numa branch com
  sentido, `<prefixo>/<tipo>/<resumo>`. A partir desta pasta,
  `python3 ../../branch.py nome --tipo <t> --resumo "<nome da sessão>"
  [--atual <branch deste lançador>]` dá o nome: tipo pelo item (bug → `fix`;
  ideia em `ciclo` → `docs`; ideia em `seguido`, spec e pendente → `feat`, ou
  `chore` se o item não é de produto); o prefixo é o da branch deste lançador,
  se tiver uma (`--atual`), senão `claude`. O **mesmo** nome vai em `--branch`
  ao `lancar.py` e em `outcome_branch` ao `create_session`. No servidor não vai
  (o `worktree.sh` dá o nome).
- **Ambiente** (o que a lista disse, passo 3, com as correções dele).
  **Servidor**: o ambiente `bridge` do repo, com nome `<servidor>:<repo>:<código>`
  (`list_environments`) — não o de um worktree. Dentro de um repo, se esta
  sessão já corre nesse ambiente, basta omitir `environment_id`; **num lançador
  de nuvem passa-se sempre**, porque omitir herdava o ambiente `nuvem`. Na raiz,
  um por repo; repo sem ambiente: não se lança, diz-se. **Nuvem** (spec 035): o
  `environment_id` do ambiente chamado `nuvem` (o mesmo para todos os repos),
  achado pelo nome no `list_environments`, e o `source_url` do repo
  (`https://github.com/<dono>/<repo>`). O modelo e a tag `lancado-por:` são os
  mesmos do servidor. Nunca o `Default`: sem ambiente `nuvem` o item vai para
  o servidor.
- **Números de spec**: o lançador não reserva números de spec (spec 047). A
  sessão escolhe o número quando escreve a spec, e as colisões resolvem-se ao
  juntar (abaixo).
- **O prompt monta-se com o script, não à mão.** Para cada sessão, a partir
  desta pasta, `python3 ../../lancar.py prompt …` imprime o prompt completo, e
  é isso que vai em `prompt` do `create_session`. O lançador decide o quê e por
  que ordem; o script garante o que é mecânico e sempre igual (a abertura pela
  citação e pela linha do nome, a linha `Modo: … · Merge: … · Ronda: …`, por
  onde começar, onde trabalha, a reserva e o `Closes`, a verificação, a
  entrega e o que a sessão nunca faz). Falha com uma mensagem clara se faltar
  a linha das escolhas ou se `--lote` vier sem `--lancador`: corrige-se a
  chamada, não se acrescenta o que falta à mão.

  A sessão «Despachar pendentes» (spec 061 US3) monta-se com `--tipo despachar`:
  `python3 ../../lancar.py prompt --tipo despachar --pendentes "163,153" --nome
  "Despachar pendentes" --repo … --modo … --merge … --ronda … --ambiente …` (os
  números pela ordem do bloco «Os teus pendentes», os que dão daqui). Vai sempre
  em Sonnet, na nuvem (servidor só se não houver nuvem), fora de qualquer lote,
  sem `--issue` e sem reserva `em-curso`: não escreve código.

  `python3 ../../lancar.py fecha --dados <ficheiro.json|->` imprime as linhas
  `Closes`/`Refs` da PR do lote a partir das sub-issues (spec 047; ver «Juntar
  e abrir a PR», passo 5).

  ```
  python3 ../../lancar.py prompt --tipo ideia|spec|bug|pendente \
    --repo <dono>/<repo> --item "<o item, tal como está escrito>" [--issue N] \
    --nome "<nome da lista>" --modo seguido|ciclo --merge dele|automatico \
    --ronda nao|sim --ambiente nuvem|servidor \
    [--lote A --lancador <id deste lançador> --branch-lote <branch>] [--paralelas "<itens das outras>"] \
    [--spec <caminho> --us "US1–US3"] [--migracao N] \
    [--conflito "<ponto em comum e o que fazer>"]... [--preview] \
    [--espera-entrou "a 030 entrou na main com a PR #120"] \
    [--branch <prefixo>/<tipo>/<resumo>]
  ```

  `--item` é o texto copiado exatamente, com a data e de onde vem (a issue,
  `docs/ideias.md` ou a secção do `docs/EM-CURSO.md`); `--nome` é o da lista,
  com as correções dele. `--modo`, `--merge` e `--ronda` são os do
  lançamento (acima), com a exceção por item e os sufixos `s`/`c`, e vão em
  **todos** os prompts. `--lote` e `--lancador` (o id de `get_session` sem
  argumentos) vão nas sessões que o lote apanha, com `--branch-lote <branch>`:
  a branch onde o lançador vai juntar (a fixa da sessão dele, ou a `lote/…` que
  vai criar), para as sessões saberem onde vai parar o trabalho; sem lote (repo `por-feature`,
  item urgente, repo só com ideias em `ciclo`, item tirado por ele) não vão, e
  a sessão abre a sua PR. `--paralelas` diz quantas sessões há neste repo e
  os itens delas; `--espera-entrou` é só do passo 6; `--preview` é o `· com
  preview` da lista.

### Preview: a label, venha a PR de onde vier

Os previews só existem no servidor, mas arrancam por uma label: uma PR aberta
com a label `preview` é apanhada pelo relógio do servidor (de 5 em 5 minutos),
seja de uma sessão do servidor ou da nuvem. Um item «com preview» (passo 3):

- a PR final (a do lote, aberta pelo lançador; ou a da sessão, fora de lote)
  leva a label: `gh api -X POST repos/<dono>/<repo>/issues/<N>/labels -f
  'labels[]=preview'`, ou o MCP do GitHub;
- a descrição diz que o endereço do preview aparece num comentário da PR em
  minutos;
- uma PR aberta **no servidor** continua a ganhar preview sozinha (o hook do
  plugin), com ou sem a label: «sem preview» só tira a label pedida.

### Reservar (spec 040)

Depois de criar cada sessão, no regime das issues: pôr `em-curso` na issue
(`issue_write` `update`, juntando às labels que já tem) e comentar nela com a
ligação da sessão (`add_issue_comment`). Numa spec lançada por US, reserva-se a
sub-issue `us` de cada US. Sem reserva, duas sessões podiam pegar na mesma.
Uma sessão que não arrancou tira a label.

## 5. Resumo, e «À tua espera»

Depois de lançar, ler o título de cada uma com `get_session` (o nome chega
uns segundos depois do arranque; se ainda não chegou, dizer "a arrancar") e
mostrar `nome → item (modelo, ambiente)`, uma linha cada:
`SKILL 2 → implementar 031 (Sonnet, nuvem)`. O nome é o da lista (com
estado, se já tiver); se a sessão ainda tiver o nome do repo (`SKILL 3`), o
hook ainda não o trocou: dizer "a arrancar". Num repo com lotes, a linha do
lote junta-se (`Lote A: 3 sessões, uma PR`).

Os itens que ficaram à espera vêm numa linha por dependência, com onde ela
está: `à espera: 031, 032 — da 030 (PR #120)`. Os que passaram do teto de
sessões no servidor vão numa linha à parte: `à espera de vaga: 034, 036`.

O lançador não pergunta se se arquiva as filhas: segue a regra de
«Arquivar as filhas», abaixo (spec 054). O ponto do que cada sessão fez e falta
fazer vem no `/metodo:fecho`; arquivar o próprio lançador é decisão dele.

### Arquivar as filhas (spec 054)

Decisão dele, 2026-12-03: **só o lançador arquiva, e só as filhas** (as sessões
com a tag `lancado-por:<id deste lançador>`). As sessões soltas e o próprio
lançador ficam com ele.

- **Quando se vê:** quando a PR do lote entra na `main` (ou a PR própria de uma
  filha, ou a da spec), e sempre que ele pergunta «como estão?».
- **Os dados de cada filha** vão para um JSON no scratchpad: `caso` (`lote`,
  `pr`, `spec` ou `parada`, esta para a que parou com perguntas e nada a
  entregar), `estado` (o `status_bucket` do `get_session`), `pr` (o estado da
  PR que conta, por `gh api`: `merged`, `open`, `closed` ou `nenhuma`),
  `pergunta_pendente` (`needs_action`, ou `blocked`), `pergunta_na_issue` (a
  issue do item tem um comentário com a pergunta e `vez:tua`),
  `trabalho_na_origin` (a branch dela existe na `origin` com commits dela) e
  `guarda_local` (a última linha `Guarda local: …` que ela mandou; se teve
  turnos depois dessa linha, pede-se de novo com `send_message` e espera-se).
- **A decisão:** `python3 <plugin>/arquivar.py decidir --dados <ficheiro>` (a
  partir da pasta desta skill, `../../arquivar.py`), que imprime
  `<veredicto>: <motivo>`:
  - `arquivar` → `archive_session`, e o resumo diz quais se arquivaram;
  - `retomar` (falhada, com trabalho na `origin`) → `send_message` a pedir que
    continue de onde ficou;
  - `perguntar` (falhada sem nada, ou PR fechada sem merge) → pergunta-se a
    ele, em escolha múltipla, escrita primeiro no chat;
  - `nao` → nada; se o motivo é dele (uma pergunta, um merge), vai para «À tua
    espera».
- **O lançador não se arquiva.** O mesmo `decidir`, com `caso: lancador`,
  `filhas_vivas` e `itens_em_espera`: com `arquivar`, corre
  `python3 <plugin>/hooks/estado-da-sessao.py --arquivar` (a partir da pasta
  desta skill: `../../hooks/estado-da-sessao.py`), sozinho no comando, e diz-lhe
  «podes arquivar o lançador» na mesma resposta (o nome passa a `🏁 arquivar`,
  spec 057); quem arquiva é ele.
- Nunca se chama `archive_session` sem o `decidir` ter dado `arquivar` na mesma
  resposta.

### À tua espera: o lançador faz de índice

Decisão dele, 2026-12-01: as perguntas ficam **no chat de cada sessão** (não há
uma caixa única); o lançador diz-lhe, pelo nome, onde o esperam. Faz-se no
resumo e **sempre que ele pergunta «como estão?»** (e é a mesma secção do
`/metodo:pendentes`). Uma secção «À tua espera», **uma linha por sessão que
espera por ele**, pelo NOME da sessão e com o quê:

```
À tua espera
- «Listas como rotinas»: 2 perguntas sobre os campos «antiga»
- «Lembretes»: spec entregue, parou nas decisões provisórias (implementa quando as confirmares)
- Lote A: fundir a #526
```

- **De onde se lê:** `list_sessions` com `mine: true` e `get_session` das
  filhas (tag `lancado-por:<id deste lançador>`): o `status_bucket` (`blocked`,
  `review_ready`), o `post_turn_summary` e o `needs_action`. **Sem ler
  transcripts inteiros** (no máximo a última mensagem, com `list_events`
  filtrado, para perceber uma pergunta).
- **Uma sessão em `seguido` que parou na spec** porque as perguntas não foram
  respondidas por ele (secção «Modo seguido» da skill `ideia`) aparece aqui
  com essa razão, e o resumo diz que sessões pararam na spec por isso.
- **Um lote** com a PR aberta e a CI verde aparece como «Lote A: fundir a
  #526», uma linha (passo 7).
- **O lançador não responde pelas sessões** nem lhes passa decisões que ele não
  lhe deu a ele, neste chat. Uma resposta que ele dê aqui a uma sessão
  concreta passa-se com `send_message` tal e qual, dita como dele. Se uma
  mensagem para uma sessão for **bloqueada pelo classificador de permissões**,
  diz-se qual foi (a sessão, pelo nome, e o que se queria dizer) em vez de a
  deixar cair em silêncio.

## 6. Os que esperam

Pedido dele, 2026-11-29 (spec 034): a feature que espera arranca sozinha
assim que a anterior funde, sem ele voltar ao lançador.

- **Vigiar a dependência.** Por cada dependência com PR aberta,
  `subscribe_pr_activity` dessa PR. Se ainda não tem PR (a sessão dela está
  a trabalhar), volta-se a ver a cada 30 minutos com `send_later`: há PR
  aberta na branch da sessão, ou a sessão já foi arquivada? Quando a PR
  aparece, subscreve-se.
- **Lançar quando funde.** Quando chega o merge da **última** dependência
  por satisfazer de um item, lança-se sem perguntar, com as regras do passo 4
  (modelo, tag `lancado-por`, a migração reservada, `--espera-entrou`) e **as
  respostas do lançamento** (modo, merge e ronda: não se voltam a perguntar).
  As dependências satisfeitas saem da vigia (`unsubscribe_pr_activity` quando
  já ninguém espera por ela). Em cadeia (a 032 espera pela 031, que espera
  pela 030), cada merge solta só o nível seguinte.
- **Lotes (spec 037).** Quem espera é o lote: um lote marcado `(espera pelo
  lote A)` é lançado quando a PR do lote A funde, a partir da `main` nova,
  sem perguntar (já foi aprovado na lista). Vigia-se a PR do lote como
  qualquer dependência e lançam-se as sessões do lote seguinte com as regras
  do passo 4 e `--espera-entrou "o lote A entrou na main com a PR #130"`. Uma
  dependência dentro do mesmo lote não existe: foi para o lote seguinte.
- **Um lote a fechar enquanto outro abre** (spec 055). Quando a PR do lote
  aberto de um repo funde, o lote seguinte desse repo (cujas sessões já
  arrancaram, sem dependência) pode juntar-se: o lançador recomeça a branch de
  junção a partir da `main` nova e junta-o (passo 7) assim que todas as sessões
  dele tiverem entregado, com os três passos do invariante. As que já
  entregaram partiram de uma `main` mais velha: o passo 1 do invariante apanha
  os conflitos, e um que obrigue a decidir comportamento vai à sessão dona.
- **Fechada sem merge**, sessão arquivada sem PR, ou lote que o `/metodo:fecho`
  deixou por fundir: não se lança o que espera por ela. Diz-se o que aconteceu
  e pergunta-se em `AskUserQuestion`: «lançar mesmo assim», «esperar» ou
  «tirar o item» (para o lote seguinte inteiro, se for o caso).
- **À espera de vaga** (spec 033): os itens marcados `(à espera de vaga)`
  são lançados quando uma sessão do servidor deixa de estar `working`
  (volta-se a ver com `send_later`, a cada 30 minutos). Um item que deixou de
  esperar pela dependência também passa pelo teto, se for para o servidor; um
  de nuvem lança-se logo.
- As sessões do lote que entrou arquivam-se pela regra de «Arquivar as
  filhas» (passo 5, spec 054).

O lançador tem de continuar vivo para isto: arquivá-lo deixa os itens em
espera por lançar. Por isso, quando o `/metodo:fecho` corre neste lançador,
a secção «Sessões lançadas» lista também os itens em espera (de que
dependem e em que PR) e avisa que arquivar os deixa por lançar. Arquivar
continua a ser decisão dele.

## 7. O lote: juntar e abrir uma só PR

Spec 037. Vale para os itens que ele aprovou em lote (passo 3), e é aqui que
as sessões entregam: com `pr: unica` **todas** as que escrevem código, em
`seguido` ou não. Uma feature fora de lote tem a sua PR, aberta pela sua
sessão, como sempre.

O objetivo é gastar menos minutos de runner e nunca descobrir erros na CI. Por
isso a certeza vem **antes** do push, e a CI é a confirmação.

### O invariante: só o lançador empurra, e em três passos

> **Invariante do push do lote.** Só o lançador faz push para a branch de um
> lote (a de integração). Antes de CADA push — o primeiro e os das
> correções — faz sempre os três passos, por esta ordem:
>
> 1. **atualizar com a `main`**: `git fetch` e `git merge origin/main` na
>    branch de integração (no primeiro push a branch acabou de sair da
>    `origin/main`, e o passo confirma que ela continua em dia);
> 2. **juntar**: as branches das sessões que mudaram desde o último push e,
>    uma vez, a subida da versão (abaixo);
> 3. **a verificação completa** do repo sobre o conjunto: o mesmo comando
>    que a CI corre (`npm run ci`, ou `scripts/verificar.sh`).
>
> Sem os três, não há push.

A verificação completa corre no sítio de onde o lançador está: **na nuvem**, no
CPU da sessão; **no servidor**, pela fila (`<plugin>/hooks/fila.sh npm run ci`,
o CPU é partilhado), e é uma só vez por lote, que é onde se apanha «juntas
partem». Se o repo declara `Verificação na nuvem: <comando>` no `CLAUDE.md` (ou
`AGENTS.md`), é esse o comando; se a suite completa não corre no contentor por
causa do **ambiente** (base de dados, locale, binários) e não do código, não se
repete em ciclo: corre-se pela fila o lint, os tipos e os testes do que mudou,
faz-se o push e a CI do GitHub é o árbitro (no máximo duas tentativas da suite
completa), e a descrição da PR diz o que não correu aqui e porquê. O guarda do
`git push` só confere que a árvore passou por **alguma** verificação da fila;
que seja a completa é regra deste invariante, não do guarda. A mesma regra
serve duas PRs que correm ao mesmo tempo: quem fundir primeiro entra, e a
outra, ao atualizar com a `main` no passo 1, volta a verificar antes do seu
próximo push.

### Juntar e abrir a PR

Quando **todas** as sessões do lote avisaram (o resumo chega por
`send_message`), o lançador, no clone do repo (o worktree no servidor; o clone
do contentor na nuvem, que é o da sessão ou se acrescenta com `add_repo`):

1. Antes do primeiro `git merge` de cada lote, corre
   `python3 <plugin>/hooks/estado-da-sessao.py --juntar <letra do lote>`, uma
   vez por lote (o título passa a `<nome> LANÇADOR 🧩 a juntar`). `<plugin>` é
   a pasta do plugin, a que fica duas acima desta skill (`../..` da pasta
   dela), por caminho absoluto: o comando corre no clone do repo, onde
   `../../hooks/` não existe.
   `git fetch`, escolhe a branch de integração e faz `git merge` de cada
   branch das sessões, **uma de cada vez, pela ordem da lista**. Só se junta
   um lote quando o repo não tem outro aberto (spec 055): se a PR do lote
   anterior do mesmo repo ainda não fundiu, as sessões deste entregam e
   esperam, e a junção começa quando ela fundir. A branch é a
   branch de desenvolvimento fixa da sessão do lançador, quando as instruções
   da sessão dizem em que branch trabalhar (sessão de nuvem), recomeçada a
   partir da `origin/main` atualizada se já tem um lote fundido (o que pede
   `git push --force-with-lease`, que só leva história já fundida). Com um só
   lote aberto por repo, a branch fixa nunca tem duas PRs de lote ao mesmo
   tempo; se mesmo assim tiver uma aberta (um lote de antes desta regra), não
   se reutiliza: usa-se `lote/<data>-<letra>`. Sem branch fixa,
   `lote/<AAAA-MM-DD>-<letra>` (`lote/2026-11-29-a`), a partir da
   `origin/main` atualizada (spec 047);
2. resolve ele os conflitos entre features. Se a resolução obrigar a decidir
   comportamento (e não só a juntar linhas), pergunta-se a ele em
   `AskUserQuestion`, com as duas leituras como opções. Os conflitos no
   `docs/EM-CURSO.md` e no `docs/ideias.md` resolvem-se ficando com as
   linhas que as outras já tiraram. **Migrações** com o mesmo número em duas
   sessões: renumera-se a segunda (e o que lhe aponta). **Specs** do lote com
   o mesmo número: renumera-se a segunda (o ficheiro, o título, as ligações que
   lhe apontam e o corpo da issue); se a `main` entretanto ganhou esse número,
   renumera-se a do lote;
3. **sobe a versão uma vez**, depois dos merges e antes da verificação
   completa: `python3 <plugin>/versao.py subir` (a partir da pasta desta skill,
   `../../versao.py`) e o commit `chore: versão X.Y.Z`. O incremento sai dos
   commits do lote todo (um `feat` num deles chega para subir o do meio). Só
   num repo cujo workflow já tem o job `tag` (`/metodo:release`); num que
   ainda não, não se sobe. Se a `main` subiu entretanto, o conflito só na
   versão resolve-se ficando com a dela e voltando a subir;
4. corre a **verificação completa** sobre o conjunto (acima), e só com ela
   verde segue; o lote também leva o workflow `pendentes` se o repo o não tiver
   (o passo do `/metodo:pr`, spec 063, num commit antes da verificação);
5. faz **um só push** da branch de integração e abre **uma só PR**, com:
   - o título a dizer que é um lote e quais as features (`Lote A: 030, 031,
     033`);
   - **uma secção por feature**, com o resumo que a sessão mandou;
   - o que se juntou à mão (conflitos) e porquê;
   - as «Decisões provisórias, a rever por ti» que as sessões deixaram, se as
     houver (uma spec que parou aí diz-o);
   - a versão que sobe (e que o merge dele é o lançamento);
   - num item «com preview» (passo 3), a label `preview` e a linha de que o
     endereço aparece num comentário da PR em minutos; num repo com
     previews, «Antes do merge, testar» por feature;
   - com o quadro em issues (spec 040), as linhas `Closes`/`Refs` saem do
     `lancar.py fecha` (spec 047), nunca à mão: uma issue de spec com US por
     fazer leva `Refs`, não `Closes`. O JSON monta-se com
     `gh api --paginate --slurp 'repos/<dono>/<repo>/issues/<N>/sub_issues?per_page=100' | jq add`
     de cada issue do lote (uma lista só, mesmo com mais de 100) e as US que
     cada sessão disse no resumo que fez. `sub_issues` é obrigatória: `[]`
     num bug ou pendente sem sub-issues:

     ```
     echo '{"155": {"sub_issues": [...], "feitas": [160, 161]}, "12": {"sub_issues": []}}' \
       | python3 ../../lancar.py fecha --dados -
     ```

     Cada linha da saída vai na descrição tal como sai;
   - a linha «Merge:» do `/metodo:pr`.

   A descrição acaba como a de qualquer PR (rodapé de atribuição). Depois de
   aberta, o lançador subscreve-a com `subscribe_pr_activity`: serve a CI
   (abaixo) e o merge (passo 6).
6. **Merge automático.** Se o lançamento escolheu `merge: automático` (e
   nenhum item do lote tem a exceção `merge teu`), o lançador liga-o à PR do
   lote como o `/metodo:pr` diz («Merge automático», com `--sessao
   merge=automatico`, incluindo o `gh api` da nuvem). Se falhar com **«Auto merge is not allowed
   for this repository»**, o repo não tem «Allow auto-merge»: diz-se **uma
   vez**, com o passo dele (Settings → General → Pull Requests → Allow
   auto-merge, no repo), e segue-se com «merge: teu» **nesse repo** (a linha da
   PR diz «Merge: teu — falta ligar Allow auto-merge no repo»).
   Sempre `merge_method=merge`, nunca squash nem rebase: o squash da #176 fundiu sem disparar a CI nem o Pendentes (a guarda `guarda-merge-commit.py` nega).
   Depois do merge do lote, confere-se que a CI da `main` e os Pendentes
   correram (`../../efeitos.py verificar <dono>/<repo> <N> --disparar`, e
   `--issue` se faltar: o passo 3 do «Merge automático» do `/metodo:pr`).
7. **O que ele vê, uma coisa por lote.** Com a CI verde: «Lote A pronto, CI
   verde: #N — funde», ou, com o merge automático ligado, «Lote A pronto, CI
   verde: #N — merge automático ligado». É a linha do lote em «À tua espera»
   (passo 5).

### Juntar à posteriori PRs soltas do mesmo lançamento

Caso real (taskmanager, 2026-12-01): 16 PRs soltas, de sessões lançadas sem
lote, juntas depois numa só, a #526. Se já houver PRs abertas do mesmo
lançamento e ele quiser uma só (ou o lançador o propuser), faz-se um lote à
posteriori, com o mesmo invariante do push:

1. branch de integração (a branch de desenvolvimento fixa da sessão, se as
   instruções dela dizem em que branch trabalhar, recomeçada a partir da
   `origin/main` se já tem um lote fundido, com `git push --force-with-lease`
   (só leva história já fundida), e nunca se ainda tem uma PR de lote aberta;
   senão `lote/<data>-<letra>`, a partir da `origin/main`) e `git merge` de cada branch das PRs, uma de cada
   vez;
2. **conflitos** resolvidos e descritos numa secção «Juntado à mão» da PR
   (o ficheiro, as duas leituras e a que ficou);
3. **migrações com o mesmo número**: renumeram-se, e o que lhes aponta; o
   mesmo para as **specs** (a segunda, ou a do lote se a `main` ganhou o
   número: o ficheiro, o título, as ligações e o corpo da issue);
4. **versão subida uma vez** (cada PR trouxe a sua: fica-se com a da `main` e
   sobe-se uma vez, como no passo 3 de cima);
5. **verificação completa** do conjunto (o invariante) e um só push;
6. **uma PR** que diz as PRs incluídas (`#501, #502…`) e **as que ficam de
   fora e porquê** (CI vermelha de fundo, depende de outra, draft, conflito que
   obriga a decidir comportamento);
7. **depois do merge** do lote, fecha as PRs originais, cada uma com um
   comentário a apontar para o lote («Incluída no lote #526»). Antes do merge
   não se fecha nenhuma.
   Confere também os efeitos do merge do lote (`../../efeitos.py`, como no
   passo 6 acima).

### A CI é a confirmação; se mesmo assim vier vermelha, corrige a sessão dona

A CI chega verde porque a verificação completa já passou aqui. Se vier
vermelha (um runner diferente, um intermitente, algo que só ali existe), cada
push na PR é outra CI inteira, por isso as correções juntam-se **antes** de
empurrar.

1. O lançador lê que testes falharam (o log da CI) e atribui cada falha à
   feature cujo diff mexe nesses ficheiros, ou no código que eles testam
   (`git diff origin/main..<branch>` de cada branch do lote).
2. Manda à sessão dona (`send_message`) a falha, com o log. Ela corrige na
   sua branch, verifica como o prompt diz, faz push da branch (sem PR) e avisa.
3. O lançador volta a juntar essa branch na de integração e faz **um só
   push** quando chegaram **todas** as correções pedidas, **com os três passos
   do invariante**. Não empurra uma correção de cada vez.
4. Se a falha não tem dona (nenhuma feature mexe ali, ou só falha com duas
   juntas), pergunta a ele em `AskUserQuestion`, com as features suspeitas
   como opções, quem corrige.
5. Não se liga a CI no push das branches por causa disto (decisão de
   2026-11-29): a CI da PR corre a cada push na branch dela, e chega.

### A verificação de cada um, em resumo

| quem | no servidor | na nuvem |
| --- | --- | --- |
| sessão de lote ou fora dele (antes do seu push) | `verificar:local` pela fila (só o que mudou) | a regra da nuvem (`/metodo:us`): a linha `Verificação na nuvem:` do repo, ou lint, tipos e os testes do que mexeu, com a CI como árbitro |
| o lançador (antes de CADA push do lote) | atualizar com a `main`, juntar, completa pela fila | atualizar com a `main`, juntar, completa |

O `verificar:local` é o script do `package.json` do repo, como a spec 033 o
define (US2). Num repo sem ele, a sessão do servidor usa `fila.sh npm run ci`
(ou o `scripts/verificar.sh`) e diz que o repo não tem o modo. A «verificação
completa» é o que a CI corre, e no claude-kit é o `scripts/verificar.sh`.

## 8. Lançar mais a meio: a segunda ronda

Pedido dele. A qualquer momento ele pode dizer **«lança mais isto»**: novas
ideias, bugs que apareceram, correções. O lançador não refaz a lista toda:
mostra **só os itens novos**, com as mesmas regras do passo 3 (modelo,
ambiente, preview, nome, dependências, teto de sessões no servidor) e, em cada
linha, **o caso em que o item caiu**. **Não volta a perguntar o modo, o merge
nem a ronda**: reutiliza as respostas deste lançador e di-las numa linha
(«Modo: seguido · Merge: teu · Ronda: não, as de há bocado»); ele só as muda
se o disser. Ele corrige como na primeira lista
(`tira o 3 do lote`, `3 servidor`, `3 sem preview`, `2 espera pelo lote A`…) e
só depois se lança.

O caso de cada item sai das regras de «A que lote vai cada item» (passo 3,
«Lotes»), pela mesma ordem. Os casos, com o que a linha diz e o que acontece:

- **independente** do que está a correr → **enche o lote do repo que ainda não
  começou a juntar** (`· enche o lote B`), ou, se partilha ficheiros com um
  item dele, entra nesse (`· mesmos ficheiros que o 2`). Sem lote por juntar
  (o único do repo já está a juntar ou tem a PR aberta), abre-se o lote
  seguinte desse repo: as sessões arrancam já, **em paralelo**, e só a junção
  espera que o lote aberto funda (spec 055). Num repo sem lote aberto, é um
  lote novo, mesmo de um só item.
- **depende** de um lote a correr (`· depende do lote A`) → lote novo
  `(espera pelo lote A)`: arranca sozinho quando o A funde (passo 6, já existe).
- **correção a algo que um lote a correr criou** (`· junta-se ao lote A`) →
  junta-se a esse lote: a sessão parte da **branch de integração** (se o
  lançador já a criou) ou da **branch da feature** (se ainda não), é lançada
  com `--lote A` e manda o seu resumo; o lançador volta a juntar e a verificar,
  com os três passos do invariante. A linha diz o que custa: `(a PR ainda não
  abriu: não custa nada)` ou `(a PR #130 já abriu: custa mais uma CI)`, e ele
  decide se o junta ou se vai à parte. Se a PR do lote já fundiu, já não há
  lote a correr: o item cai em «independente».
- **bug urgente** (`· urgente`) → fora de lote, com PR própria e pequena (e a
  versão sobe nela, como em qualquer sessão fora de lote). Os lotes apanham-no
  quando atualizarem com a `main` (passo 1 do invariante). Corre em paralelo
  com a PR do lote aberto. Quem fundir primeiro entra; o outro, ao atualizar
  com a `main`, volta a verificar (o invariante do passo 7 trata disto, sem
  aviso especial).

O lançador decide o caso pelo texto do item e pelo que corre (os lotes, as
branches e PRs das sessões: `list_sessions`, as PRs abertas); **na dúvida
pergunta-se**, como nas perguntas de ordem do passo 3, e nunca se assume em
silêncio. As migrações dos itens novos reservam-se como no
passo 4, e os de nuvem não contam para o teto.
