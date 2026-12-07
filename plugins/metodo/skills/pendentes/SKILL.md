---
name: pendentes
description: Mostrar, a meio da conversa, o que está pendente — o quadro (issues, ou o docs/EM-CURSO.md e o docs/ideias.md), com pull primeiro e as entradas que parecem já feitas assinaladas; com `minha` ou `tua`, só o lado do Claude ou só o dele (spec 058). Só lê, não apaga nem commita. Usar quando ele chamar /metodo:pendentes ou perguntar o que está pendente, em curso, de quem é a vez, ou que ideias há.
---

# Pendentes

Retrato do que está por fazer, para ele decidir o que vem a seguir — sem
fechar a sessão. É a metade "onde é que o projeto está" do `/metodo:fecho`,
sem a outra metade e sem mexer em nada.

## Só um lado: `minha` ou `tua` (spec 058)

- **Sem argumento**: tudo, como abaixo.
- **`/metodo:pendentes minha`**: só o que é a vez do Claude; **`/metodo:pendentes
  tua`**: só o que é a vez dele (decisões, ações, terreno, app). Depois do pull
  (passo 1), no regime das issues a lista é a do script do plugin, que
  `/metodo:despachar` também usa (a mesma ordem nos dois):

      python3 <plugin>/despachar.py lista --lado <minha|tua> --repo <dono/repo> --onde <nuvem|servidor>

  (`<plugin>` é a pasta dois níveis acima desta skill; sem `gh` que responda,
  as issues vêm do MCP para um ficheiro e passa-se `--issues <ficheiro>`.) No
  regime dos ficheiros, só as secções do `docs/EM-CURSO.md` desse lado (e, em
  `minha`, as ideias por trabalhar).
- Mostra-se a lista como o script a agrupa, cada item com o nome e a sessão
  que o tem (regra «Números no chat»), e o «Parece feito» e o «Estado» como
  abaixo. Continua a **só ler**.
- Última linha: «Para os fazer: `/metodo:despachar <lado>`.»

## 1. Pull primeiro

`git fetch --prune` e `git pull --ff-only`, mesmo que o hook de arranque já o
tenha feito: outra sessão pode ter acabado (e apagado) uma entrada há minutos,
e listar um ficheiro velho é mostrar-lhe trabalho que já não existe. Se o pull
não der (alterações por commitar, branch divergente), ler os ficheiros da
`origin/main` (`git show origin/main:docs/EM-CURSO.md`) e dizer que foi isso.

Na raiz `~/repos` (que não é repo), fazer isto para cada repo que tenha
`docs/EM-CURSO.md` ou `docs/ideias.md`.

## 2. Ler e cruzar com o git

**Repo sem `docs/EM-CURSO.md` nem `docs/ideias.md` (spec 040, guia `issues.md`)**: lê-se das issues
abertas, uma `list_issues` por label e sem `body`: `vez:tua`, `vez:minha`,
`vez:servidor` (passos no servidor, spec 045), `vez:terreno`, `vez:app` (as
secções do quadro), `spec` com as sub-issues `us`
abertas (as US que faltam), e `ideia` (as por trabalhar). Cruza-se com o git
como abaixo (uma issue cujo `Closes #N` já entrou na `main` está a fechar-se
mal: assinala-se em «Parece feito»). **Reservas esquecidas**: issues com
`em-curso` sem branch nem PR aberta aparecem numa linha própria, para ele
decidir tirar a label; esta skill só lê e não a tira.

Num repo com o ficheiro, como se segue.

- **`docs/EM-CURSO.md`** — todas as entradas, agrupadas como o ficheiro já as
  agrupa (de quem é a vez: decisão dele, ação fora do Claude Code, produção,
  specs por implementar, por confirmar no terreno, por implementar).
- **`docs/ideias.md`** — só as **por trabalhar**. Cada repo marca à sua
  maneira: secção "Por trabalhar" (asdecopos), "→ Desenvolvida em" na ideia
  (moneymanager), ou a ideia sai quando vira spec (os outros). O que já liga a
  uma spec fica numa linha de contagem.

Para cada entrada do EM-CURSO, ver se parece já feita: o commit, PR ou spec a
que ela liga, `git log origin/main --since=<data da entrada>` com as palavras
dela, `gh pr list --state merged --search <palavras>`. Uma entrada que bate com
trabalho integrado leva **⚠ parece feito** e o commit ou PR que o mostra. Numa
linha de "Specs por implementar", procurar cada US que falta
(`git log origin/main --grep '<00X> US<n>'`): a que já tem commit na
`origin/main` leva **⚠ parece feito**, com o commit.

### Desta sessão ou de outras

Decisão dele, 2026-11-16 (spec 022). Como no `/metodo:fecho`, separa-se o que
é **desta sessão** do resto. Desta sessão é o que ela fez, abriu, escreveu ou
deixou a meio: as PRs que abriu, as entradas do quadro que acrescentou ou
reescreveu (`git diff <base da branch>..HEAD -- docs/EM-CURSO.md`), as specs
que escreveu e as decisões e os testes que surgiram nela. **De outras
sessões** é tudo o resto, haja ou não uma sessão viva com ele. Num pendentes a
meio de uma sessão que ainda não mexeu em nada, é tudo de outras sessões.

Cada item de outras sessões leva a sessão que o tem, com o nome e o estado
(`SKILL 2 🔵 PR aberto`), ligada como manda a regra «Números no chat» do
hook de arranque (specs 016 e 052): `list_sessions` com `mine: true` e, em cada
sessão viva, a branch (`get_session`, `current_branches`) contra a branch da
PR ou o número da spec nos commits, ou a tag `lancado-por` com o item no
prompt (abaixo). Sem ligação certa, `(sem sessão)`; sem dar para saber,
`(sessão por apurar)`. Nunca um palpite.

### Num lançador: o que as sessões já pegaram

Só quando esta sessão é um lançador — o título (`get_session` sem
argumentos) contém `LANÇADOR`. Nas outras sessões salta-se, e a ligação
item → sessão faz-se só pela branch e pela PR (acima).

- As sessões que ele lançou: `list_sessions` com `mine: true` (o filtro
  `tags` só funciona fora de uma sessão), as criadas depois desta; a cada
  uma, `get_session` e ficam as que têm a tag `lancado-por:<id desta sessão>`
  nas `tags`.
- De cada uma, o estado: `get_session` (o nome com o estado — 💡 🔨 🔵 📄… —
  e o `status_bucket`) e as PRs abertas do repo dela (`gh pr list`; num lançador de nuvem, onde `gh pr`
  é recusado, `gh api repos/<dono>/<repo>/pulls`).
- Ligar a sessão ao item do quadro que ela pegou: pelo texto do prompt de
  lançamento (`list_events` com `kinds: ["user"]`, o primeiro): o item vem lá
  entre «», tal como está no quadro, e é esse texto que se procura na linha
  do `EM-CURSO.md` ou do `ideias.md`; ou pela branch/PR. Só se liga com certeza — item sem sessão que se
  reconheça fica `(sem sessão)`; nunca se liga um item por palpite.

- **O que espera por ele, sessão a sessão** (decisão dele, 2026-12-01: as
  perguntas ficam no chat de cada sessão, e o lançador faz de índice). Das
  mesmas filhas lê-se o `post_turn_summary` e o `needs_action` (com o
  `status_bucket`: `blocked`, `review_ready`), **sem ler transcripts
  inteiros**, e fica uma linha por sessão que o espera, pelo NOME dela e com o
  quê: `«Listas como rotinas»: 2 perguntas sobre os campos «antiga»`; uma sessão
  em `seguido` que parou na spec por falta de respostas dele diz-o
  (`«Lembretes»: spec entregue, parou nas decisões provisórias`); um lote com a
  PR aberta e a CI verde é `Lote A: fundir a #526`. Esta skill só lê: não
  responde pelas sessões nem lhes passa decisões que ele não deu no chat.

**Não apagar nem reescrever nada.** Arrumar o quadro é do `/metodo:fecho` (ou
dele, se pedir aqui a seguir). Esta skill só lê.

## 3. Mostrar

Uma feature citada pelo número leva também o nome e a sessão que a tem
(`015 — versão do plugin no arranque (SKILL 2)`): regra «Números no chat»
do hook de arranque, specs 016 e 052.

Num lançador, **primeiro de tudo** vem a secção **À tua espera**: uma linha por
sessão lançada que espera por ele, pelo nome e com o quê (acima), e uma por
lote. É o índice: as perguntas em si estão no chat de cada sessão.

Curto, para ler no telemóvel, por esta ordem:

1. **Espera por ele** — só o desta sessão: as PRs dela por fazer merge, as
   decisões e ações dele que surgiram nela. Primeiro, porque são as que
   travam o resto.
2. **Espera por mim** — só o desta sessão: o que ela deixou a meio ou por
   confirmar, e as specs que ela escreveu, com as US que faltam.
3. **O que falta de outras sessões** (spec 022) — o resto, por tipo, cada
   item com a sessão que o tem (acima):
   1. **PRs abertas** — número, título curto e, quando há, se está à espera
      de merge ou com o CI vermelho. As da ronda noturna (spec 028: branch
      `auto/<spec>-us<N>`, em draft) vão numa linha só, `🌙 ronda: PR #N
      (028 US2) em draft para rever`, e, se existir
      `~/.local/state/ronda/<hoje>.log`, as linhas dele a seguir (o que a
      ronda fez ou porque não fez nada);
   2. **É a tua vez** — decisões e ações dele no quadro;
   3. **É a minha vez** — por implementar, a meio;
   4. **Specs por implementar** — com as US que faltam;
   5. **Por confirmar no terreno** — toda, como está no quadro.

   Num lançador, o que uma sessão lançada já pegou fica aqui, com ela:
   `<item> — SKILL 2 🔵 · PR #114`.
4. **⚠ Parece feito** — o que se pode tirar do quadro, com a prova. Perguntar
   se se tira (em escolha múltipla), não tirar.
5. **Ideias por trabalhar** — uma linha cada; no fim, "+N já com spec".
6. **Estado**, numa linha — a versão (última tag, `git describe --tags
   --abbrev=0 origin/main`), o CI da `main` (último run, verde ou vermelho:
   `gh api 'repos/{owner}/{repo}/actions/runs?branch=main&per_page=1' --jq
   '.workflow_runs[0].conclusion'` — REST, porque o `gh` do servidor (2.4)
   não tem `run list --branch`) e as PRs abertas
   (`gh pr list --state open`: número e título curto). Na raiz, uma linha
   destas dentro do bloco de cada repo.

Uma secção ou sub-categoria sem nada não aparece: nem o título, nem «Nada
pendente». O que é desta sessão nunca aparece também em «O que falta de
outras sessões», nem o contrário.
«Por confirmar no terreno» mostra-se toda, como está no quadro: é aqui que
ele vê o quadro inteiro (o `/metodo:fecho` só mostra o da sessão).

Uma linha por entrada, em linguagem de negócio, com a referência (US, PR,
ficheiro) no fim. Na raiz, um bloco por repo, e os repos sem nada pendente
numa linha só no fim. Se um repo não tiver nenhum dos dois ficheiros, não se
cria — diz-se que não tem.
