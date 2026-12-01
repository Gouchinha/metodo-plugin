---
name: lancador
description: Tornar a sessão num lançador — propõe uma sessão nova para cada pendente que é a vez do Claude (issues `vez:minha`, ou o docs/EM-CURSO.md), para cada spec por implementar e para cada ideia por trabalhar (issues `ideia`, ou o docs/ideias.md), e reserva o que lança com a label `em-curso`; lança as que ele escolher, cada uma no modelo que a regra pede e só depois de fundir a feature de que depende; as implementações do mesmo repo saem em lotes de até 4, com uma só PR e uma só CI, verificada por inteiro antes do push; a meio, ele pode pedir «lança mais isto». Corre no servidor ou numa sessão de nuvem; na raiz ~/repos do servidor faz isto para todos os repos. Usar quando ele pedir um lançador, para lançar sessões para os pendentes ou ideias, ou chamar /metodo:lancador.
---

# Lançador de sessões

> **Outro agente:** sem `create_session` nem `AskUserQuestion`, não lanças sessões: escreve o prompt de cada uma e entrega-o a ele para as abrir; pergunta no chat, numerada.

Uma ideia por sessão sai mais barata do que várias numa sessão longa: o
contexto de uma não pesa nas outras. O lançador só serve para isso — escolher
e lançar. Depois de lançar, o que lhe resta é lançar os que esperavam por
outra feature quando ela funde (passo 6), juntar os lotes numa só PR (passo
7), lançar o que ele pedir a meio (passo 8), e o `/metodo:pendentes` e o
`/metodo:fecho`, que o acompanham.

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
- **A folga** (passo 3) só tem a linha do load e da fila no servidor; na nuvem
  diz só as sessões ativas no servidor e o teto.
- **Juntar um lote** (passo 7) precisa do clone do repo do lote: o da sessão,
  ou acrescenta-se com `mcp__claude-code-remote__add_repo` (`access: "push"`),
  que diz como o clonar, e `register_repo_root` depois de clonar.
- **Lançar** é igual: `create_session`, `list_sessions`, `send_message`,
  `subscribe_pr_activity` e `send_later` existem nos dois. Um lançador de
  nuvem que manda um item para o servidor passa sempre o `environment_id` do
  `bridge` do repo (sem ele, a sessão herdava o ambiente `nuvem`).

Em tudo o que se segue, «worktree no servidor» e «clone do contentor na nuvem»
são a mesma coisa vista de dois sítios.

## 1. O nome primeiro

Correr `python3 <plugin>/hooks/estado-da-sessao.py --lancador` (a partir da
pasta desta skill: `../../hooks/estado-da-sessao.py`), sozinho no comando. O
hook do estado troca o nome desta sessão de `SKILL` para `SKILL LANÇADOR`
(ou `REPOS LANÇADOR`, `MONEY 2 LANÇADOR`…) e liberta o nome que ela tinha:
num lançador `SKILL`, a primeira sessão lançada fica `SKILL`, as outras
`SKILL 2`, `SKILL 3`… Na app, segue o pedido que o hook devolve para mudar o
título.

O hook dos nomes lê a reserva, por isso o nome fica livre logo. Mas um
`nome-da-sessao.py` anterior a 2026-10-09 lia o título do registo, que só
muda na mensagem seguinte dele — por isso, e porque ele tem de escolher,
**nunca se lança na mesma resposta** em que se correu o `--lancador`:
lança-se depois de ele escolher os itens (passo 3).

## 2. Pull e o que há para lançar

Como no `/metodo:pendentes` (pull primeiro, cruzar com o git), mas só entram:

- do `docs/EM-CURSO.md`, a secção **"É a minha vez"** (o que espera pelo
  Claude). "É a tua vez" e "Por confirmar no terreno" ficam de fora: são
  decisões e verificações dele;
- do `docs/EM-CURSO.md`, a secção **"Specs por implementar"**: um item por
  spec, com as US que faltam (`[SKILL] implementar 007 — … (faltam US1–US3)`);
- do `docs/ideias.md`, as ideias **por trabalhar**.

**Repo sem `docs/EM-CURSO.md` nem `docs/ideias.md` (spec 040, guia `issues.md`)**: a lista vem das
issues abertas, com `list_issues` por label e sem `body`:

- `vez:minha` (o que espera pelo Claude; `vez:tua`, `vez:terreno` e `vez:app`
  ficam de fora);
- as sub-issues `us` abertas, uma por US que falta de cada `spec` (agrupadas
  por spec: `[SKILL] implementar 007 — … (faltam US1–US3)`);
- as `ideia` abertas.

**Fica de fora o que tem a label `em-curso`**: outra sessão já o reservou. Se
uma tem `em-curso` mas nenhuma branch nem PR aberta, diz-se numa linha (reserva
esquecida) e fica de fora até ele decidir.

Os repos que ainda têm o `docs/EM-CURSO.md` seguem a lista acima (ficheiros).

O que parece já feito (commit ou PR integrada que bate com a entrada) não
entra na lista — diz-se numa linha no fim, com a prova.

Na raiz `~/repos` (que não é repo), faz-se para cada repo. Na nuvem não há
raiz: faz-se para os repos a que o lançador chega (acima).

### De que depende cada item (spec 034)

Uma feature que assenta noutra não arranca antes de a outra fundir: senão
implementa contra uma `main` que ainda não a tem, e depois são rebases e
retrabalho. Por isso, antes da lista, decide-se de que depende cada item.

**De onde vem a dependência de uma spec:**

- a linha `**Depende de:** …` da spec, logo a seguir ao parágrafo de origem
  (o `/metodo:ideia` põe-na em toda a spec nova). `nenhuma` quer dizer que
  não depende; `taskmanager 030` é uma feature de outro repo;
- o README das fases, se o repo o tiver (`docs/features/README.md`, ou o
  que o `AGENTS.md` (ou `CLAUDE.md`, num repo que ainda não converteu) do repo indicar): uma fase posterior depende das
  anteriores ainda por fundir.

Quando a linha e o README se contradizem, não ganha nenhum dos dois:
pergunta-se (passo 3).

**Para cada item da lista** (specs por implementar, ideias por trabalhar e
pendentes «É a minha vez»):

- **spec por implementar** — a linha «Depende de» e o README das fases;
- **ideia ou pendente** — o texto dele: quando cita uma feature ainda por
  fundir ou diz que assenta noutra, ou quando reescreve a mesma spec ou
  skill que uma PR aberta está a mudar (`gh pr list` e os ficheiros de cada
  uma; na nuvem `gh pr` é recusado: `gh api repos/<dono>/<repo>/pulls` lista as
  abertas e `gh api repos/<dono>/<repo>/pulls/<N>/files` os ficheiros).

Uma dependência está **satisfeita** quando a feature está toda na
`origin/main`: a spec já não tem linha em «Specs por implementar» e não há
PR aberta dela. Senão está **por satisfazer**, e guarda-se onde ela está:
nesta lista (o número do item), numa sessão a trabalhar (o nome), ou numa PR
aberta (o número). Com o quadro em issues do GitHub (spec 040), «spec por
implementar», «ideia» e «pendente» são as issues desse tipo, e uma
dependência está satisfeita quando a issue `spec` dela está fechada.

Nunca se assume em silêncio — pergunta-se (passo 3):

- uma spec **sem a linha «Depende de»** (anterior à spec 034): não é
  «nenhuma» por omissão;
- um **ciclo** (a 031 espera pela 032 e a 032 pela 031): não se resolve
  sozinho;
- a linha e o README das fases contradizem-se;
- numa ideia ou pendente, há suspeita de dependência mas o texto não a
  afirma.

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

### A folga da máquina e da CI (spec 033)

Por cima da lista, uma linha com a folga, para ele ver antes de escolher.
**No servidor:**

`servidor: load 3.2 em 4 núcleos · fila 1/2 a correr, 0 à espera · 3 sessões
ativas no servidor (teto 5) · CI do taskmanager: nível GitHub`

**Na nuvem** não há load nem fila (o CPU do servidor não se mede daqui, e o
da nuvem é de cada sessão), por isso a linha diz só as sessões ativas no
servidor e o teto, que continuam a valer para os itens que forem para o
servidor:

`nuvem: 3 sessões ativas no servidor (teto 5) · CI do taskmanager: nível GitHub`

- **load**: `/proc/loadavg` (1 min) e os núcleos do `nproc`. Só no servidor.
- **fila**: os locks `/tmp/metodo-verificar-*.lock` tomados (`flock -n`
  falha) e os processos `fila.sh` à espera; o número de vagas é o do
  `fila.sh` (metade dos núcleos, ou `METODO_VAGAS`). Só no servidor.
- **sessões ativas no servidor**: as de `list_sessions` com `mine: true`,
  num ambiente `bridge`, com `status_bucket` `working`. As lançadas na
  nuvem (`anthropic_cloud`) **não contam**, porque não pesam no servidor.
  Igual nos dois sítios.
- **CI**: o nível vem da variável `RUNNER_LABELS` de cada repo da lista
  (`gh variable get RUNNER_LABELS`; na nuvem,
  `gh api repos/<dono>/<repo>/actions/variables/RUNNER_LABELS`):
  `ubuntu-latest` é o GitHub, uma label `ubicloud-*` é a Ubicloud (spec 024).
  Com algum repo da lista na Ubicloud, a linha diz que cada CI ali custa
  dinheiro (e sugere os lotes da spec 037, se estiver implementada).

**O teto é de 5 sessões no servidor** (o número dele, 2026-11-29; vale também
a partir de um lançador de nuvem): lança-se na mesma resposta até lá chegar. O que passa fica na lista marcado
`(à espera de vaga)` e é lançado quando uma sessão do servidor deixa de
estar `working` (passo 6). **O load não trava**: quem segura o CPU é a fila
da verificação (`fila.sh`). Com o load acima do dobro dos núcleos, a linha
avisa (`load 9.1 — acima do dobro dos núcleos`) e ele decide. Ele muda o
teto ao responder à lista (`teto 8`); vale para este lançador.

### As escolhas do método (spec 038)

Antes da lista, lê-se o que ele já escolheu (skill `escolhas`;
`<plugin>/escolhas.py`, a partir desta pasta `../../escolhas.py`). Só se
pergunta o que falta e não decide um motivo fixo (skill `escolhas`, «Perguntar»:
uma só ronda, e guarda-se o que ele responder).

- **Ambiente** (`ambiente`: servidor | nuvem). Por item, corre-se
  `escolhas.py ambiente [--motivo <motivo>]` e a linha que ele escreve é a que
  entra no resumo da sessão:
  - um **motivo fixo da spec 035** (o item precisa do Docker ou do servidor:
    `--motivo docker|servidor`; não há nenhum ambiente chamado `nuvem` no
    `list_environments`: `--motivo sem-nuvem`) manda sempre: o item vai para o
    servidor, seja qual for o valor guardado, a linha diz o motivo e não a
    escolha, e nem se pergunta nem se lê a escolha. **Os previews já não são
    motivo**: uma PR com a label `preview` é apanhada pelo servidor, venha de
    onde vier (abaixo, «Preview»);
  - **sem motivo fixo**, o valor guardado (sessão, variável, repo ou global)
    substitui o «na dúvida, nuvem» da 035. **A sugestão que a lista faz para
    um item conta como nível «sessão»** (`--sessao ambiente=<valor>`): um
    «esta sessão: nuvem» no pedido, ou a sugestão aceite por ele, vale só para
    essa sessão e não se guarda. O que ele corrigiu na lista ganha.
  - Sem valor em nenhum sítio, vale o «na dúvida, nuvem» (a linha di-lo) e,
    se o trabalho precisa da escolha, pergunta-se uma vez.
- **Preview** (`preview`: sim | nao, sem valor de fábrica). Decide se a PR
  final do item leva a label `preview` (abaixo, «Preview»). Por item, com
  `escolhas.py efetivo preview` corrido na pasta do repo (na nuvem, no clone da
  sessão ou, para os outros repos, sem pasta: vale a regra do «sem valor»). **Sem
  valor, sugere `sim` em repos que declaram previews e `nao` nos outros**: um
  repo declara previews quando tem `previews.json` na `origin/main`, com `tipo`
  que não é `nenhum` nem `workers` (na nuvem, `gh api
  repos/<dono>/<repo>/contents/previews.json`), ou é um dos repos do
  `previews/legado.json` do claude-kit. Um valor guardado ou dito na lista
  ganha à regra, como em todas as escolhas.
- **Estratégia de PR** (`pr`: por-feature | unica). Lê-se uma vez por repo,
  com `escolhas.py efetivo pr` (corrido na pasta do repo, para ler o
  `docs/escolhas.md` dele), e diz-se a origem numa linha
  (`escolhas.py linha pr`: «Estratégia de PR: unica, do repo»):
  - **`por-feature`**, ou sem valor (`por-feature (sem valor: como hoje)`): o
    lançador faz o que sempre fez, uma PR por feature, e nada do que está
    abaixo muda;
  - **`unica`**: liga o comportamento da spec 037 (lançador com PR única): o
    lançador propõe os lotes de features, e o como (tamanho dos lotes,
    dependências, branch de integração) está em «Lotes» (abaixo) e no passo 7.
    O branch de integração não entra no prompt de cada sessão por causa desta
    escolha: só as de lote levam o ponto 8 do passo 4.
- **Modo, merge e ronda** (`modo`: ciclo | seguido; `merge`: dele |
  automatico, spec 042; `ronda`: perguntar | nao | sim). **Lêem-se sempre,
  antes de lançar**, com `escolhas.py efetivo modo|merge|ronda` (e `pr`, acima),
  corridos na pasta do repo de cada item (lê o `docs/escolhas.md` dele). O
  lançador di-los **numa linha por cima da lista**, com a origem
  (`escolhas.py linha`): «Modo: seguido, do global · Merge: automático, do
  global · PR: unica, do global · Ronda: não, do global». O `modo`, o `merge`
  e a `ronda` seguem no prompt de **cada** sessão lançada (ponto 2, abaixo),
  para elas não os perguntarem a ele. Com `pr: unica`, uma ideia em `seguido`
  não entra em lotes: abre a sua PR, como as ideias hoje (US1.3 da 037); os
  lotes valem para as specs por implementar.

### Lotes: uma PR e uma CI para várias features (spec 037)

Pedido dele, 2026-11-29. Cada sessão com a sua PR é uma CI por feature, e
mais uma por cada correção. Por isso a lista **propõe** juntar as
implementações do mesmo repo em lotes, com uma só PR e uma só CI. É uma
proposta: ele confirma ou corrige, e um item urgente pode sair sozinho.
**Só se propõem lotes num repo cuja estratégia de PR (`pr`, acima) é `unica`**;
com `por-feature` (ou sem valor) a lista fica como sempre, uma PR por feature,
e o resto desta secção não se aplica.

- **Quem entra.** As specs por implementar e os pendentes «É a minha vez»
  de um mesmo repo, em lotes de **4, no máximo** (ele muda o tamanho ao
  responder). Cada lote tem uma linha de cabeçalho (`Lote A — [SKILL] 3
  features, uma PR`) e por baixo os itens numerados, como sempre. **Ficam de
  fora** as ideias por especificar (`/metodo:ideia`): são PRs de docs, que
  não correm a suite (spec 006), e juntá-las não poupa nada.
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
- **O que ele pode fazer ao responder:** mudar o tamanho de um lote, mover
  itens de um lote para outro, ou tirar um item do lote (`tira o 3 do lote`),
  que volta a ter PR própria, como hoje. **Sem correção, valem os lotes
  propostos.** Os lotes aprovados aqui são os que o passo 6 lança depois,
  sem voltar a perguntar.
- **O teto e a CI.** Os itens de um lote contam um a um para o teto de
  sessões no servidor. Num repo na Ubicloud, a linha da folga já diz que cada
  CI custa dinheiro: é onde os lotes mais poupam.
- **Ir à CI com a certeza feita.** O objetivo é gastar menos minutos de runner
  e nunca descobrir um erro na CI: por isso a PR só abre depois de a
  verificação completa do repo ter passado sobre o conjunto, e a CI é a
  confirmação (passo 7). Quem empurra e como está no invariante do passo 7.
- **Mais a meio.** Um lote aprovado não fecha a porta: ele pode pedir «lança
  mais isto» a qualquer momento, e os itens novos entram em lotes novos, ou
  juntam-se a um que corre (passo 8).

### A lista

Uma feature citada pelo número leva também o nome e a sessão que a tem
(`015 — versão do plugin no arranque (SKILL 2)`): regra «Features no chat»
do hook de arranque, spec 016.

Uma lista numerada, uma linha por item, em linguagem de negócio, com o repo
na raiz (`[MONEY] …`), o nome que a sessão vai ter entre «» antes da descrição
e o modelo e o ambiente propostos no fim (`— Opus · nuvem`, ver passo 4):
`3. «Títulos das lançadas» — corrigir os títulos das sessões lançadas — Opus · nuvem`.
Ele pode corrigir o nome e o modelo ao responder; o que ele corrigiu ganha.

**O ambiente** (spec 035) vem logo a seguir ao modelo, separado por `·`: o
sugerido pela regra do passo 4 («Onde corre cada sessão») e pelo
`escolhas.py ambiente` (acima):
`3. «Ordem das features» — implementar 031 — Sonnet · nuvem`.
Um item que não pode ir para a nuvem já sai com o motivo fixo, sempre um
destes três:

- `· servidor (Docker)` — precisa do Docker do servidor;
- `· servidor (mexe no servidor)` — deploy, runners, systemd,
  `previews/instalar.sh`, túneis, ou um item da raiz `~/repos`;
- `· servidor (sem ambiente nuvem)` — o `list_environments` não tem nenhum
  ambiente chamado `nuvem` (um só serve todos os repos; cria-se como em «O
  ambiente `nuvem`», abaixo).

Ele corrige na mesma resposta em que escolhe os itens: `<n> servidor` ou
`<n> nuvem` para um item, `todas <ambiente>` (`todas nuvem`) para todos. O que
ele corrigiu ganha à sugestão, como no modelo. Se mandar para a nuvem um item
com motivo fixo, o lançador diz porque não dá (o motivo, numa linha) e
mantém-no no servidor.

**O preview** vem no fim da linha, `· com preview`, nos itens cuja escolha
`preview` (acima) dá `sim`:
`3. «Ordem das features» — implementar 031 — Sonnet · nuvem · com preview`.
Quer dizer que a PR final do item (a do lote, aberta pelo lançador; ou a da
sessão, fora de lote) leva a label `preview` (passo 4, «Preview»). Precisar de
preview **não manda o item para o servidor**. Ele liga e desliga por item na
mesma resposta: `3 preview`, `3 sem preview`, `todas preview`; o que ele
corrigiu ganha à sugestão. Num lote, a PR leva a label se algum item dele for
«com preview», e o preview mostra o lote todo.

Por baixo do cabeçalho da lista, uma linha diz o `modo` resolvido (a mesma da
linha de cima: `Modo: seguido, do global`) e explica os sufixos, só para ideias
por especificar: `3s` lança a ideia 3 em `seguido` (a sessão faz a spec, a
implementação e a PR), `3c` lança-a em `ciclo` (a sessão para na spec) e `3`
lança-a no `modo` resolvido (`escolhas.py efetivo modo`, por omissão `ciclo`).
Quando o padrão é `seguido`, o `c` é a saída; quando é `ciclo`, o `s`. O sufixo
ganha ao valor guardado. Vale só para ideias por especificar: em itens que já
são specs ou US, o sufixo não se aplica.

Com lotes, a lista agrupa-se por lote (acima): o cabeçalho do lote, e os
itens por baixo, numerados seguidos de um lote para o outro, para ele os
escolher pelo número. Um item que fica fora de lote (urgente, de um repo sem
PR única, ou tirado por ele) vem depois dos lotes, à parte.

Um item com dependência por satisfazer leva no fim de onde ela está:
`· espera pela 030 (PR #120)`, ou `· espera pela 030 (item 2)` quando a 030
está nesta lista e vai ser lançada agora, ou `· espera pela 030 (SKILL 2)`
quando está numa sessão a trabalhar. Os que podem arrancar já não levam
nada:
`4. «Ordem das features» — implementar 031 — Sonnet · espera pela 030 (item 2)`.
Se ele escolhe um item e deixa de fora a dependência dele, que também não
está numa sessão nem numa PR, ninguém a vai fazer e o item ficava à espera
para sempre: diz-se isso numa linha, antes de lançar, e ele decide.

**O nome** (spec 041) é o que aparece na lista de sessões da app, com o estado
à frente: até 30 caracteres, em português e em linguagem de negócio (o que o
item faz, não o ficheiro em que mexe), sem repo — também na raiz —, sem número
de spec, sem emoji e sem `«` `»`. Dois itens da mesma lista não têm o mesmo
nome, nem o de uma sessão viva: os títulos das de `list_sessions` (`mine:
true`), do servidor e da nuvem, comparados sem o estado à frente (`🔨 US2/6`,
`🔵 PR aberto`…) e sem diferenças de maiúsculas e acentos. Uma sessão de nuvem não vê as reservas do
servidor, por isso é aqui que o nome fica livre entre as duas (spec 035). Ele responde com os números, ou "todas" (é a
resposta por omissão). Mesmo que ele já tenha dito "lança tudo" no pedido,
mostra-se a lista e espera-se pelo "sim" (passo 1). Escolha em texto e não em AskUserQuestion: uma lista
de mais de quatro itens não cabe nas opções.

Se dois itens mexem claramente no mesmo código ou dependem um do outro (ex.:
duas ideias que correm os mesmos testes), sugerir juntá-los numa sessão só —
juntar é decisão dele. Vale também para dois itens em que um vai reescrever
o que o outro escreve no mesmo ficheiro central (passo 4, «Pontos de
conflito»); se ele não juntar, entram com o aviso do ponto 3 do prompt.

## 4. Lançar

Lançam-se agora só os itens **sem dependência por satisfazer** (passo 2) e
até ao **teto de sessões no servidor** (passo 3); os que passam do teto
ficam `(à espera de vaga)`. Só os itens que vão para o servidor contam: os de nuvem não contam para o teto e
lançam-se logo (spec 035). Os que esperam ficam para o passo 6, mas os números de spec deles
reservam-se já, no mesmo momento que os dos outros (abaixo).

### Onde corre cada sessão (spec 035)

A sugestão do ambiente de cada item (passo 3) segue esta regra, que
não depende do modelo: um item Opus e um Sonnet seguem a mesma.

**Servidor**, sempre, com o motivo fixo na linha:

- tudo o que é da raiz `~/repos` (trabalha com vários repos de uma vez, e uma
  sessão de nuvem só tem um) → `mexe no servidor`. O próprio lançador não é um
  item: pode estar no servidor ou na nuvem (acima) e segue as filhas de onde
  estiver;
- itens que precisam do Docker do servidor → `Docker`; de deploy, ou que
  mexem no servidor em si (runners, systemd, `previews/instalar.sh`, túneis)
  → `mexe no servidor`;
- sem nenhum ambiente chamado `nuvem` no `list_environments` → `sem ambiente
  nuvem` (qualquer repo, e diz-se como criá-lo). Não se lança no `Default`:
  não tem o setup script.

**Nuvem** para o resto: as ideias por especificar (`/metodo:ideia`), as
specs por implementar e os pendentes «É a minha vez» que não caem na lista
acima. Na dúvida, nuvem: tira carga ao servidor. **Precisar de preview não é
motivo para o servidor**: a PR leva a label `preview` e o servidor apanha-a
(«Preview», abaixo).

- Ex.: `[SKILL] corrigir o túnel do preview` → servidor (mexe no servidor).
- Ex.: `[MONEY] implementar 031 — ordem das features` → nuvem.

**O ambiente `nuvem`** (spec 035, US6, agora um só para todos os repos): um
ambiente pessoal chamado exatamente `nuvem`, criado com `create_environment`
(é ele quem aprova) ou nas definições. O setup script é o
`scripts/nuvem-setup.sh` do claude-kit, colado tal e qual (sem `REPO=`): corre
na pasta dos checkouts e prepara cada repo git que lá estiver, liga o
PostgreSQL quando o repo o usa, corre o `npm ci` quando há `package-lock.json`
e, se um passo falhar, avisa e segue (um setup script que falha não deixa a
sessão arrancar). Um repo novo, ou futuro, não precisa de ambiente próprio:
entra pelo `source_url`. Sem nenhum ambiente chamado `nuvem` no
`list_environments`, o lançador manda o item para o servidor e diz como o
criar.

Com um motivo fixo corre-se `escolhas.py ambiente --motivo
docker|servidor|sem-nuvem`; sem ele, `escolhas.py ambiente` (passo 3,
«As escolhas do método»).

### Pontos de conflito (spec 034)

Sessões em paralelo pisam-se em sítios previsíveis. Antes de lançar,
cruzam-se os itens que vão correr ao mesmo tempo — os lançados agora e os
que ainda trabalham (tag `lancado-por`, como no `/metodo:pendentes`) — com
estes pontos:

- migrações da base de dados (o número da próxima);
- navegação e menus;
- `docs/EM-CURSO.md`, `docs/ideias.md`, `docs/pages.md`;
- o mesmo `SKILL.md` ou outro ficheiro central;
- a versão do plugin ou da app: fora de lote cada sessão sobe-a no último
  commit (ponto 9 do prompt), e um conflito só na versão resolve-se ficando
  com a da `main` e voltando a subir (`versao.py subir`); num lote ninguém lhe
  toca.

**Migrações:** num repo com migrações numeradas, reserva-se um número por
sessão que vá criar uma, como os números de spec (livre acima do maior na
`origin/main` e nas branches remotas). O número vai no prompt (ponto 4).

Cada ponto em comum entra no ponto 3 do prompt de cada sessão lançada agora
(e das que o passo 6 lançar depois), com a sessão com que o partilha e o
que fazer (abaixo).

### As sessões

Uma sessão por item (ou grupo), com `mcp__claude-code-remote__create_session`,
todas na mesma resposta:

- **`model` pelo tipo de item** (spec 014), nunca omitido — sem ele a sessão
  herda o do lançador (Sonnet):
  - ideia por especificar (`/metodo:ideia`) e bug (`/metodo:depurar`) →
    `claude-opus-5-5`;
  - spec por implementar (`/metodo:us`) e pendente «É a minha vez» →
    `claude-sonnet-5-5`;
  - item claramente mecânico que **não toca em código nem em testes** (subir
    a versão num `.json`, renomear num `.md`, copiar um ficheiro de
    configuração tal e qual) → `claude-haiku-5-5`. Um item mecânico que mexe
    em código ou em testes vai para `claude-sonnet-5-5`: a guarda da spec 026
    (`hooks/so-sonnet-implementa.py`) nega edições a código fora do Sonnet, e
    uma sessão em Haiku começava já contra ela.

  Em dúvida entre dois tipos, o mais caro só se o item obrigar a decidir
  algo; senão, o mais barato. Um modelo que ele corrigiu na lista ganha.
  Uma ideia lançada em `seguido` nasce no modelo das specs (o mesmo que as
  ideias usam acima); a implementação segue a US3.2 da 042: o sub-agente
  Sonnet da 026, salvo `modelo-implementacao: o-da-conversa`.
- **`tags`: `lancado-por:<session_id deste lançador>`**. Lê-se o id antes
  de lançar, com `get_session` sem argumentos, e é esse valor que entra em
  todas as chamadas — nunca um espaço por preencher. É por esta tag que o `/metodo:pendentes` e
  o `/metodo:fecho` acham as sessões que ele lançou: a tag vive na API e não
  no disco do servidor, por isso acha-as pela tag, tanto as do servidor como as da nuvem.
- **Sem `title`**: o nome vai no prompt (ponto 1, abaixo). O hook dos nomes
  dá-lhes `SKILL`, `SKILL 2`… ao arrancar e reserva o nome; na primeira
  mensagem, o hook do estado lê a linha do nome e troca a reserva para ele
  (spec 041). É a reserva que deixa o estado (💡, 🔨, 🔵, 📄…) aparecer à
  frente do nome. Com `title`, o hook dos nomes tratava-o como dado à mão e
  não reservava nada — perdia-se o estado. Na nuvem não há hook dos nomes
  nem reserva: o hook do estado cria-a ele, com o nome dessa linha
  (spec 035), e o estado aparece como no servidor.
- **Ambiente** (o que a lista disse, passo 3, com as correções dele):
  - **servidor**: o ambiente `bridge` do repo, com nome
    `<servidor>:<repo>:<código>` (`list_environments`) — não o de um worktree
    (`asdecopos-varrer-ideias`). Dentro de um repo, se esta sessão já corre
    nesse ambiente, basta omitir `environment_id`; se corre num de worktree,
    passa-se o do repo. **Num lançador de nuvem passa-se sempre**, porque
    omitir herdava o ambiente `nuvem`. Na raiz, um por repo. Repo sem
    ambiente: não se lança, diz-se.
  - **nuvem** (spec 035): o `environment_id` do ambiente chamado `nuvem` (o
    mesmo para todos os repos), achado pelo nome no `list_environments`, e o
    `source_url` do repo (`https://github.com/<dono>/<repo>`). O modelo e a tag
    `lancado-por:` são os mesmos do servidor. Nunca o `Default`: sem ambiente
    `nuvem` o item vai para o servidor (`· servidor (sem ambiente nuvem)`).
- **Números de spec**: num repo com `docs/features/`, reservar um número
  livre por cada ideia, para as sessões em paralelo não escolherem o mesmo.
  Livre quer dizer acima do maior em `origin/main` **e** nas branches
  remotas (`git fetch` e `git ls-tree --name-only <branch> docs/features/`
  para cada `origin/*`): uma spec numa PR aberta já ocupa o número.
- **O prompt** de cada uma, em português, leva:
  1. **A abertura da sessão**, que o prompt exige por esta ordem e antes de
     qualquer chamada a ferramentas (sem `Read`, `Bash`, `Skill` nem
     `AskUserQuestion` primeiro; só depois destas duas linhas vem o resto,
     spec 017: o prompt tem muito texto e ele tem de reconhecer a ideia logo):
     1.º o item tal como está escrito e de onde vem (a issue, com o `#N`, ou
     `docs/ideias.md` ou a secção do `docs/EM-CURSO.md`; o prompt traz-o entre
     «»), copiado exactamente,
     com a data, sem cortes nem reformulações, **em citação** (`> …`, linha a
     linha se tiver várias): a **primeira linha da primeira resposta**; 2.º,
     logo a seguir, sozinha numa linha e exactamente neste formato, a linha do
     nome da lista (passo 3): `Nome da sessão: «Títulos das lançadas»` — é por
     ela que a sessão fica com esse nome (spec 041). O prompt dá o exemplo da
     abertura, e a sessão responde igual, com o item dela:

     ```
     > #123 · 2026-11-30 — corrigir os títulos das sessões lançadas
     Nome da sessão: «Títulos das lançadas»
     ```

     O prompt avisa que uma primeira resposta que abra com uma ferramenta, ou
     com «Vou começar por…», está errada (só 3 de 14 sessões abriram assim);
  2. por onde começar: `/metodo:ideia` para uma ideia; para um pendente,
     `/metodo:us` (por implementar) ou `/metodo:depurar` (um bug); para uma
     spec por implementar, `/metodo:us`, com o caminho da spec e as US que
     faltam. **Todo o prompt leva a linha** `Modo: <valor> · Merge: <valor> ·
     Ronda: <valor>` (o nível «sessão» da 038), com os valores de
     `escolhas.py efetivo modo|merge|ronda` (os que o lançador leu e disse por
     cima da lista, guardados ou resolvidos), para a sessão não perguntar o
     modo, o merge nem a ronda (US2.4 da 042, já no `/metodo:ideia`). Uma
     ideia com o sufixo `s` leva `Modo: seguido` e uma com `c` leva `Modo:
     ciclo`, seja qual for o valor guardado; o `merge` continua a ser o de
     `efetivo merge` se tiver valor, senão a sugestão que acompanha o modo
     (`automatico` com `seguido`, `dele` com `ciclo`). Só uma chave **sem valor
     nenhum** fica fora da linha, e essa a sessão pergunta;
  3. onde trabalha, numa de duas variantes, que vai **sempre** no prompt,
     mesmo sem outras sessões no repo:
     - **No servidor**: trabalha num worktree seu, sem mexer na pasta
       principal — criado com `scripts/worktree.sh <repo> <branch>` do
       claude-kit, que lhe dá a porta e o `.env` próprios (spec 029).
     - **Na nuvem** (spec 035): corre num contentor de nuvem com um clone
       fresco do repo, numa branch sua; não há previews no contentor nem o
       `~/.claude` do servidor; o contentor é efémero, por isso tudo vai em
       commit e push, e abre a PR no fim, sem ninguém lho pedir. Num item
       «com preview» a PR leva a label `preview` e a descrição diz que o
       endereço aparece num comentário da PR em minutos; sem preview, a PR
       diz que o teste no preview fica por fazer, e que quem o faz é o
       `/metodo:fecho` ou ele. O CPU do contentor é só da sessão. Se o repo
       usa PostgreSQL e o `pg_lsclusters` o mostrar `down` (o setup script só
       corre num contentor novo, não quando a sessão retoma), liga-o com
       `pg_ctlcluster <versão> <cluster> start`.

     Com outras sessões em paralelo neste repo, diz quantas são e os itens
     delas numa linha, para não se pisarem; e, por cada ponto de conflito em comum
     (acima), com que sessão é e o que fazer. Ex.: `partilhas o
     lancador/SKILL.md com a sessão da 032: antes de dar a PR por pronta,
     faz rebase e mantém o que ela já mudou`; a versão não é ponto de
     conflito de que se avise: tem regra própria (ponto 9);
  4. o número de spec reservado, se houver, e o da migração;
  5. **no regime das issues**, o número da issue (`#N`) e: que a sessão põe a
     label `em-curso` nela se ainda não estiver (o lançador já a pôs, ver
     «Reservar»), que a tira se abandonar o item, e que a PR que o conclui
     leva `Closes #N` (a da última US também o da spec) e fecha a issue, o que
     tira a reserva. Não há conflitos de `ideias.md` nem de `EM-CURSO.md` para
     avisar. **No regime dos ficheiros**: que, quando o item ficar feito ou com spec, tira só a sua linha do
     `ideias.md` ou do `EM-CURSO.md`, na sua PR — numa spec por implementar,
     a linha encolhe no commit de cada US e sai no da última
     (`/metodo:us`), não se apaga à mão; e que, como as outras
     sessões tiram linhas vizinhas do mesmo ficheiro, antes de dar a PR por
     pronta faz rebase na `origin/main` e, num conflito nesses ficheiros,
     fica com as linhas que as outras já tiraram. A linha e os anexos dela
     seguem a secção «Formato do `docs/ideias.md`» do `/metodo:ideia`;
  6. num item que esperava (passo 6), que a dependência já está na `main`
     e com que PR: `a 030 entrou na main com a PR #120`;
  7. **a verificação e o push**, que dependem de onde corre:
     - **no servidor** (spec 033): a verificação local corre pela fila
       (`<plugin>/hooks/fila.sh <comando>`, o `verificar:local` do repo se
       existir) e só se faz push depois de ela passar: o hook do plugin
       bloqueia um `git push` com código por verificar. Um push por US, com os
       commits locais até lá. O CPU é partilhado, por isso é só o que mudou;
     - **na nuvem**: antes do seu único push, **junta a `origin/main`** à
       sua branch (`git fetch` e `git merge origin/main`) e corre a
       **verificação completa** do repo, o mesmo comando que a CI corre
       (`npm run ci`, ou `scripts/verificar.sh`), e não o `verificar:local`.
       O CPU é da sessão, por isso correr tudo não pesa em ninguém. Corre-se
       através do `fila.sh` na mesma, que num contentor não espera por
       ninguém: é ele que deixa o marcador que o hook do `git push` confere.
       Assim a CI é só a confirmação;
  8. **numa sessão de lote** (spec 037, ver «Lotes» no passo 3), além do que
     já leva: que faz parte do lote X, com os outros itens do lote numa
     linha; o id do lançador (para o `send_message`); e que **não abre PR**.
     O resto do que diz o `/metodo:us` mantém-se:
     - trabalha no seu worktree (no servidor) ou no clone do contentor (na
       nuvem), numa branch sua a partir da `origin/main`
       (`feat/<spec>-<nome>`, como hoje);
     - **não toca na versão**: o lançador sobe-a uma vez ao juntar (ponto 9);
     - antes de dar a feature por acabada, verifica como o ponto 7: **no
       servidor**, o `verificar:local` do repo pela fila (se o repo não o
       tiver, a verificação de hoje, e diz que o repo não tem o modo);
       **na nuvem**, junta a `origin/main` e corre a verificação completa;
     - corre a revisão do `/metodo:pr` ao diff da sua feature
       (`/code-review`, lacunas de verificação e, quando se aplica, o
       `/security-review`) e trata os achados como esse passo diz;
     - faz **um só push** da branch (sem PR) e manda ao lançador
       (`send_message`) o resumo que será a secção dela na PR única: o que
       muda e que US cobre, os testes que entraram e o que correu
       localmente, os achados e o destino de cada um, e «Depois do merge,
       testar» (e «Antes do merge, testar» num repo com previews);
     - depois de avisar, **fica à espera**: pode ter de corrigir a sua
       feature (passo 7, CI vermelha). Não se arquiva antes de a PR do lote
       estar na `main`.
  9. **a versão** (modelo único, `/metodo:release`): a versão sobe dentro da
     PR, o merge dele é o lançamento e a CI põe a tag; o Claude nunca cria
     tags nem faz commits de versão na `main`. O incremento não se pergunta:
     sai dos commits (`<plugin>/versao.py`). **Fora de lote**, a sessão sobe-a
     como último commit antes da PR (`chore: versão X.Y.Z`, por cima da
     `main` atualizada). **Numa sessão de lote não se toca na versão.** Só
     num repo cujo workflow já tem o job `tag`; num que ainda não, vale o
     fluxo antigo da `/metodo:release`.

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

## 5. Resumo

Depois de lançar, ler o título de cada uma com `get_session` (o nome chega
uns segundos depois do arranque; se ainda não chegou, dizer "a arrancar") e
mostrar `nome → item (modelo, ambiente)`, uma linha cada:
`SKILL 2 → implementar 031 (Sonnet, nuvem)`. O nome é o da lista (com
estado, se já tiver); se a sessão ainda tiver o nome do repo (`SKILL 3`), o
hook ainda não o trocou: dizer "a arrancar".

Os itens que ficaram à espera vêm numa linha por dependência, com onde ela
está: `à espera: 031, 032 — da 030 (PR #120)`. Os que passaram do teto de
sessões no servidor vão numa linha à parte: `à espera de vaga: 034, 036`.

O lançador não pergunta se se arquiva. O ponto do que cada sessão fez e
falta fazer vem no `/metodo:fecho`, e é aí que ele decide.

## 6. Os que esperam

Pedido dele, 2026-11-29 (spec 034): a feature que espera arranca sozinha
assim que a anterior funde, sem ele voltar ao lançador.

- **Vigiar a dependência.** Por cada dependência com PR aberta,
  `subscribe_pr_activity` dessa PR. Se ainda não tem PR (a sessão dela está
  a trabalhar), volta-se a ver a cada 30 minutos com `send_later`: há PR
  aberta na branch da sessão, ou a sessão já foi arquivada? Quando a PR
  aparece, subscreve-se.
- **Lançar quando funde.** Quando chega o merge da **última** dependência
  por satisfazer de um item, lança-se sem perguntar, com as regras do passo
  4 (modelo, tag `lancado-por`, o número reservado, o prompt com o ponto 6).
  As dependências satisfeitas saem da vigia (`unsubscribe_pr_activity`
  quando já ninguém espera por ela).
- **Em cadeia** (a 032 espera pela 031, que espera pela 030), cada merge
  solta só o nível seguinte: a 032 é lançada quando a PR da 031 fundir, e
  para isso vigia-se a 031 a partir do momento em que é lançada.
- **Fechada sem merge**, ou sessão arquivada sem PR: não se lança o que
  espera por ela. Diz-se o que aconteceu e pergunta-se em `AskUserQuestion`:
  «lançar mesmo assim», «esperar» ou «tirar o item».
- **À espera de vaga** (spec 033): os itens marcados `(à espera de vaga)`
  são lançados quando uma sessão do servidor deixa de estar `working`
  (volta-se a ver com `send_later`, como acima, a cada 30 minutos). Um item
  que deixou de esperar pela dependência também passa pelo teto antes de ser
  lançado, se for para o servidor; um de nuvem lança-se logo.
- **Lotes (spec 037).** Quem espera é o lote: um lote marcado `(espera pelo
  lote A)` é lançado quando a PR do lote A funde, a partir da `main` nova,
  sem perguntar (já foi aprovado na lista, passo 3). Vigia-se a PR do lote
  como qualquer dependência (`subscribe_pr_activity`, passo 7) e lançam-se as
  sessões do lote seguinte com as regras do passo 4 (incluindo o ponto 8) e o
  ponto 6 do prompt (`o lote A entrou na main com a PR #130`). Uma
  dependência dentro do mesmo lote não existe: foi para o lote seguinte. Esta
  secção diz **o que** já pode ser lançado; o teto diz **quando** há folga.
- **Fechada sem merge**, ou lote que o `/metodo:fecho` deixou por fundir: a
  mesma pergunta de cima (`lançar mesmo assim`, `esperar` ou `tirar`), para o
  lote seguinte inteiro.
- **As sessões do lote que entrou** podem ser arquivadas: decide-se no
  `/metodo:fecho`, como hoje.

O lançador tem de continuar vivo para isto: arquivá-lo deixa os itens em
espera por lançar. Por isso, quando o `/metodo:fecho` corre neste lançador,
a secção «Sessões lançadas» lista também os itens em espera (de que
dependem e em que PR) e avisa que arquivar os deixa por lançar. Arquivar
continua a ser decisão dele.

## 7. O lote: juntar e abrir uma só PR

Spec 037. Só vale para os itens que ele aprovou em lote (passo 3). Uma
feature fora de lote tem a sua PR, aberta pela sua sessão, como sempre.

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
partem». O guarda do `git push` só confere que a árvore passou por **alguma**
verificação da fila; que seja a completa é regra deste invariante, não do
guarda. A mesma regra serve duas PRs que correm ao mesmo tempo: quem fundir
primeiro entra, e a outra, ao atualizar com a `main` no passo 1, volta a
verificar antes do seu próximo push.

### Juntar e abrir a PR

Quando **todas** as sessões do lote avisaram (o resumo chega por
`send_message`), o lançador, no clone do repo (o worktree no servidor; o clone
do contentor na nuvem, que é o da sessão ou se acrescenta com `add_repo`):

1. `git fetch`, cria a branch de integração `lote/<AAAA-MM-DD>-<letra>`
   (`lote/2026-11-29-a`) a partir da `origin/main` atualizada, e faz `git
   merge` de cada branch das sessões, **uma de cada vez, pela ordem da lista**;
2. resolve ele os conflitos entre features. Se a resolução obrigar a decidir
   comportamento (e não só a juntar linhas), pergunta-se a ele em
   `AskUserQuestion`, com as duas leituras como opções. Os conflitos no
   `docs/EM-CURSO.md` e no `docs/ideias.md` resolvem-se como no passo 4
   (ponto 5): fica-se com as linhas que as outras já tiraram;
3. **sobe a versão uma vez**, depois dos merges e antes da verificação
   completa: `python3 <plugin>/versao.py subir` (a partir da pasta desta skill,
   `../../versao.py`) e o commit `chore: versão X.Y.Z`. O incremento sai dos
   commits do lote todo (um `feat` num deles chega para subir o do meio). Só
   num repo cujo workflow já tem o job `tag` (`/metodo:release`); num que
   ainda não, não se sobe. Se a `main` subiu entretanto, o conflito só na
   versão resolve-se ficando com a dela e voltando a subir;
4. corre a **verificação completa** sobre o conjunto (acima), e só com ela
   verde segue;
5. faz **um só push** da branch de integração e abre **uma só PR**, com:
   - o título a dizer que é um lote e quais as features (`Lote A: 030, 031,
     033`);
   - **uma secção por feature**, com o resumo que a sessão mandou;
   - o que se juntou à mão (conflitos) e porquê;
   - a versão que sobe (e que o merge dele é o lançamento);
   - num item «com preview» (passo 3), a label `preview` e a linha de que o
     endereço aparece num comentário da PR em minutos; num repo com
     previews, «Antes do merge, testar» por feature;
   - com o quadro em issues (spec 040), um `Closes #N` por cada US que o
     lote fecha.

   A descrição acaba como a de qualquer PR (rodapé de atribuição). Depois de
   aberta, o lançador subscreve-a com `subscribe_pr_activity`: serve a CI
   (abaixo) e o merge (passo 6).

### A CI é a confirmação; se mesmo assim vier vermelha, corrige a sessão dona

A CI chega verde porque a verificação completa já passou aqui. Se vier
vermelha (um runner diferente, um intermitente, algo que só ali existe), cada
push na PR é outra CI inteira, por isso as correções juntam-se **antes** de
empurrar.

1. O lançador lê que testes falharam (o log da CI) e atribui cada falha à
   feature cujo diff mexe nesses ficheiros, ou no código que eles testam
   (`git diff origin/main..<branch>` de cada branch do lote).
2. Manda à sessão dona (`send_message`) a falha, com o log. Ela corrige na
   sua branch, verifica como no ponto 7 do prompt (no servidor, o `verificar:local`
   pela fila; na nuvem, junta a `origin/main` e corre a verificação completa),
   faz push da branch (sem PR) e avisa.
3. O lançador volta a juntar essa branch na de integração e faz **um só
   push** quando chegaram **todas** as correções pedidas, **com os três passos
   do invariante** (atualizar com a `main`, juntar, verificação completa). Não
   empurra uma correção de cada vez.
4. Se a falha não tem dona (nenhuma feature mexe ali, ou só falha com duas
   juntas), pergunta a ele em `AskUserQuestion`, com as features suspeitas
   como opções, quem corrige.
5. Não se liga a CI no push das branches por causa disto (decisão de
   2026-11-29): a CI da PR corre a cada push na branch dela, e chega.

### A verificação de cada um, em resumo

| quem | no servidor | na nuvem |
| --- | --- | --- |
| sessão de lote (antes do seu push) | `verificar:local` pela fila (só o que mudou) | `git merge origin/main` e a verificação completa |
| sessão fora de lote (antes do push) | `verificar:local` pela fila | `git merge origin/main` e a verificação completa |
| o lançador (antes de CADA push do lote) | atualizar com a `main`, juntar, completa pela fila | atualizar com a `main`, juntar, completa |

O `verificar:local` é o script do `package.json` do repo, como a spec 033 o
define (US2): um só nome, sem outra declaração. Num repo sem ele, a sessão do
servidor usa a verificação de hoje (`fila.sh npm run ci`, ou o
`scripts/verificar.sh`) e diz que o repo não tem o modo. A «verificação completa» é o que a
CI corre, e no claude-kit é o `scripts/verificar.sh`.

## 8. Lançar mais a meio: a segunda ronda

Pedido dele. A qualquer momento ele pode dizer **«lança mais isto»**: novas
ideias, bugs que apareceram, correções. O lançador não refaz a lista toda:
mostra **só os itens novos**, com as mesmas regras do passo 3 (modelo,
ambiente, preview, nome, dependências, teto de sessões no servidor) e, em cada
linha, **o caso em que o item caiu**. Ele corrige como na primeira lista
(`tira o 3 do lote`, `3 servidor`, `3 sem preview`, `2 espera pelo lote A`…) e
só depois se lança.

Os quatro casos, com o que a linha diz e o que acontece:

- **independente** do que está a correr (`· independente`) → um lote novo, ou
  uma sessão fora de lote se for um item só, **em paralelo** com o que corre.
  Quem fundir primeiro entra; o outro, ao atualizar com a `main`, volta a
  verificar (o invariante do passo 7 trata disto, sem aviso especial).
- **depende** de um lote a correr (`· depende do lote A`) → lote novo
  `(espera pelo lote A)`: arranca sozinho quando o A funde (passo 6, já existe).
- **correção a algo que um lote a correr criou** (`· junta-se ao lote A`) →
  junta-se a esse lote: a sessão parte da **branch de integração** (se o
  lançador já a criou) ou da **branch da feature** (se ainda não), tem o
  prompt de uma sessão de lote (ponto 8 do passo 4) e manda o seu resumo; o
  lançador volta a juntar e a verificar, com os três passos do invariante. A
  linha diz o que custa: `(a PR ainda não abriu: não custa nada)` ou `(a PR
  #130 já abriu: custa mais uma CI)`, e ele decide se o junta ou se vai à
  parte. Se a PR do lote já fundiu, já não há lote a correr: o item cai em
  «independente».
- **bug urgente** (`· urgente`) → fora de lote, com PR própria e pequena (e a
  versão sobe nela, como em qualquer sessão fora de lote). Os lotes apanham-no
  quando atualizarem com a `main` (passo 1 do invariante).

O lançador decide o caso pelo texto do item e pelo que corre (os lotes, as
branches e PRs das sessões: `list_sessions`, as PRs abertas); **na dúvida
pergunta-se**, como nas perguntas de ordem do passo 3, e nunca se assume em
silêncio. Os números de spec e de migração dos itens novos reservam-se como no
passo 4, e os de nuvem não contam para o teto.
