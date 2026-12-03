---
name: fecho
description: Relatório de fecho de sessão, em qualquer projeto — o que se perde se fechar agora (trabalho por commitar, commits só nesta máquina, PRs a meio, worktrees esquecidos) e onde o projeto está (o que se fez, estado, pendentes, ideias por trabalhar). Resolve o que é do Claude, pergunta o que é decisão dele, apaga as branches inúteis (locais e remotas) e arruma o quadro de pendentes. Usar quando ele perguntar se pode arquivar a sessão, se acabámos, ou pedir o ponto de situação do dia.
---

# Fecho de sessão

> **Outro agente:** sem `AskUserQuestion`, pergunta no chat, numerada, com as opções por letra (`1a`, `1b`); sem os hooks do plugin, faz à mão o que eles fariam (pull, estado).

Responde a duas perguntas de uma vez:

1. **O que é que se perde se fechar agora?** — trabalho por commitar, commits só
   nesta máquina, PRs a meio, worktrees esquecidos.
2. **Onde é que o projeto está?** — o que se fez, o que falta, o que está em
   curso, que ideias esperam, e se a produção está de pé.

A primeira impede um erro. A segunda evita que a sessão seguinte reconstrua o
contexto do zero.

**Se o projeto tiver regras próprias de fecho** — no `AGENTS.md` (ou `CLAUDE.md`, num repo que ainda não converteu), numa skill de
projeto, num runbook — essas ganham a esta. Isto é o que se faz quando não há.

## 1. Levantar o estado

Primeiro, ver se o projeto já tem o fecho escrito num script:

```bash
grep -E '"(fecho|close|wrap|status)"' package.json    # ou ls scripts/ | grep -i fecho
```

Se existir (ex.: `npm run fecho`), correr isso — dá o retrato todo de uma vez e
conhece as convenções da casa. Se não existir, o levantamento à mão:

```bash
git fetch --all --prune --quiet

git worktree list                                  # cada um é um sítio onde pode haver trabalho solto
git -C <caminho> status --short                    # por commitar
git -C <caminho> rev-list --count @{upstream}..HEAD # só nesta máquina

git log --since='24 hours ago' --no-merges --pretty='%h %s' origin/<principal>

gh pr list --state open --json number,title,statusCheckRollup
gh run list --limit 15 --json headBranch,conclusion,status,name
```

O varrimento é por **worktree**, não só pela pasta onde estou: trabalho
esquecido noutra árvore é exatamente o que se perde sem dar por isso.

Num repo com previews, também os **previews das PRs** (specs 012 e 023): a varredura desliga os
das PRs já fechadas, e o registo diz os que ficam vivos.

```bash
python3 ~/repos/claude-kit/previews/preview.py varrer
jq -r '.previews[] | "\(.repo) #\(.pr) \(.estado) https://\(.host)"' ~/.local/state/previews/registo.json
```

Os das PRs desta sessão que continuam abertas entram no relatório, com o link:
não impedem de arquivar, porque o timer desliga-os quando a PR fechar. Isto
corre no servidor, onde estão os previews; numa sessão de nuvem não há
`previews/preview.py` nem registo: o preview de uma PR sua (a que pediu pela
label `preview`) vê-se no comentário da própria PR, e entra no relatório com o
link desse comentário.

Separar o que se encontra em duas pilhas:

**Não arquivar ainda** — perde-se alguma coisa:

- ficheiros por commitar, em qualquer worktree;
- commits que só existem nesta máquina;
- PR **verde e por fazer merge** (decisão dele, ver abaixo);
- PR com checks **vermelhos**;
- migrations / alterações de schema por commitar — nunca aplicar a um ambiente
  remoto a partir de um ficheiro que não está no git.

A parte do git confere-se também com a guarda do plugin (spec 054), a partir
da pasta desta skill `../../arquivar.py`:

```bash
python3 <plugin>/arquivar.py local     # Guarda local: limpa | suja — …
```

Numa sessão solta (sem a tag `lancado-por`) o fecho só diz se pode arquivar:
**nunca chama `archive_session`**, quem arquiva é ele (decisão dele,
2026-12-03). Uma sessão lançada é arquivada pelo seu lançador, pela regra de
«Arquivar as filhas» do `/metodo:lancador`. Uma pergunta dele por responder
não prende a sessão se já estiver na issue (comentário e `vez:tua`).

**Fica por arrumar** — não se perde nada:

- ramo principal local atrás do remoto;
- worktree cujo ramo já está integrado no principal;
- branches inúteis, locais ou remotas (ver abaixo);
- PR ainda a verificar (checks a correr).

E os gastos desta sessão — o script está no plugin, em `hooks/gastos.py` (a
partir da pasta desta skill: `../../hooks/gastos.py`), e sem id encontra a
sessão atual pela pasta onde se está:

```bash
python3 <plugin>/hooks/gastos.py sessao
```

## 2. Resolver o que for meu

**Sem perguntar:**

- Correções dele nesta sessão que ainda não ficaram escritas → registá-las
  primeiro (`/metodo:licao`), para o commit delas entrar no resto deste
  passo — é a última oportunidade antes de a sessão esquecer.
- Ficheiros por commitar → commitar na branch de trabalho, seguindo a convenção
  de mensagens do repositório (ver `git log` e o `AGENTS.md` (ou `CLAUDE.md`, num repo que ainda não converteu) do projeto: prefixos
  `feat:`/`fix:`, trailers, referências a issues). Se for trabalho que ele não
  pediu, perguntar antes de commitar.
- Commits por empurrar → empurrar.
- Ramo principal atrasado → `git pull`.
- Worktree já integrado → removê-lo (script do projeto se houver, senão
  `git worktree remove <caminho>`).
- Branches inúteis → apagá-las, locais e remotas (abaixo). Depois dos
  worktrees, para que as branches deles já estejam livres.

**Decisão dele, sempre:**

- **PR verde por fazer merge** — perguntar. Onde o deploy é automático no merge,
  isso é pôr em produção agora. Se ele fizer o merge, responder com o que
  testar, como e onde (a secção "Depois do merge, testar" do `/metodo:pr`).
  Uma PR de docs que **este fecho** abriu e fundiu no plano B de «Escrever em
  `docs/`» (passo 3) não conta aqui, nem aparece em «O que espera por ti»
  (spec 027).
- **PR com checks vermelhos** — mostrar o que falhou e propor a correção, não
  deixar só o diagnóstico.

### Branches inúteis

Inútil é a branch que não guarda nada que a principal não tenha — apagá-la não
perde trabalho:

- **integrada ou vazia** — a ponta já está na principal (merge normal,
  fast-forward, ou criada e nunca usada);
- **mergeada por squash ou rebase** — há uma PR mergeada com essa branch
  e a ponta da branch é **exatamente** a ponta (`head.sha`) dessa PR. Se tiver commits
  depois do merge, já não é inútil.

```bash
principal=$(gh repo view --json defaultBranchRef --jq .defaultBranchRef.name)

git branch --format='%(refname:short)' --merged "origin/$principal"        # locais integradas ou vazias
git branch -r --format='%(refname:lstrip=3)' --merged "origin/$principal"  # remotas idem (ignorar HEAD)
# squash e rebase: branch e ponta de cada PR mergeada. REST porque o gh do
# servidor (2.4) não tem o campo headRefOid; mais de 100 PRs → &page=2…
gh api 'repos/{owner}/{repo}/pulls?state=closed&per_page=100' \
  --jq '.[] | select(.merged_at) | "\(.head.ref) \(.head.sha)"'
git rev-parse <branch> origin/<branch>                                     # pontas, para comparar

# intocáveis
gh pr list --state open --json headRefName
git worktree list --porcelain | sed -n 's|^branch refs/heads/||p'
```

**Nunca se apaga**, mesmo que pareça inútil: a principal, uma branch com PR
aberta, uma branch aberta num worktree (pode ser de outra sessão a trabalhar em
paralelo), nem uma branch local com commits por empurrar. Uma branch com
trabalho que não está na principal e sem PR mergeada **não é inútil** — fica, e
se estiver esquecida vai para os pendentes do relatório, não para o lixo.

Apaga-se **sem perguntar** e lista-se no relatório:

```bash
git push origin --delete <branch> ...   # remotas
git branch -D <branch> ...              # locais (-D porque o git não reconhece o squash; já se verificou acima)
```

E de caminho, garantir que o GitHub apaga a branch sozinho no merge, para o lixo
não nascer:

```bash
gh api repos/{owner}/{repo} --jq .delete_branch_on_merge
gh api -X PATCH repos/{owner}/{repo} -F delete_branch_on_merge=true   # se vier false
```

Se o PATCH falhar por falta de permissões, dizer no relatório e seguir.

## 3. Arrumar o quadro de pendentes

**Repo sem `docs/EM-CURSO.md` nem `docs/ideias.md` (spec 040, guia `issues.md`)**: o quadro são as
issues. Nada de commit `docs:` para o arrumar:

- o que a sessão concluiu fecha com a PR (`Closes #N`); se uma issue concluída
  ficou aberta, fecha-se como `completed` com a prova; o que ficou a meio tem o
  corpo reescrito para dizer só o que falta;
- **reservas esquecidas**: as issues com `em-curso` sem branch nem PR aberta
  (`list_issues` com `labels: ["em-curso"]`, cruzado com `list_branches` e as
  PRs abertas) vão para o relatório, e propõe-se tirar-lhes a label; só se tira
  com o sim dele;
- **o que sobra desta sessão nasce sozinho**, sem a pergunta do fim (spec
  045): uma issue por passo, com a label de vez, pelo guia `issues.md`
  («Quando nasce um pendente»), depois de procurar se já há uma aberta que o
  cubra. Os testes no terreno não: nascem no merge, pelo workflow `pendentes`;
- os anexos órfãos: `ideias.py orfaos --corpos` com os corpos de todas as issues abertas (ver `/metodo:ideia`); o
  `ideias.py validar` não se corre.

O resto desta secção descreve o regime dos ficheiros, para os repos que ainda
têm o `docs/EM-CURSO.md`.

Se o projeto tiver um ficheiro de pendentes vivo (`docs/EM-CURSO.md`, `TODO.md`,
`NOTES.md` ou equivalente), antes de dizer que pode arquivar:

- **Apagar** o que ficou feito nesta sessão — não se marca "✅", não se risca,
  apaga-se. O histórico já vive no `git log`; uma segunda cópia à mão só serve
  para divergir da primeira. O commit `docs:` que o apaga segue pelo caminho
  de «Escrever em `docs/`», abaixo.
- **Reescrever** o que ficou a meio para dizer só o que **falta**.
- **Não acrescentar** nada sem ele dizer que sim (spec 021). O que sobra desta
  sessão vai para a pergunta do fim (secção «O que entra no EM-CURSO», abaixo).

Depois de arrumar, separar o quadro para o relatório (specs 018 e 022):

- **Desta sessão** — o que ela fez, abriu, escreveu ou deixou a meio: as PRs
  que abriu; as entradas do `EM-CURSO.md` que acrescentou ou reescreveu, isto
  é, as que mudaram nos commits dela
  (`git diff <base da branch>..HEAD -- docs/EM-CURSO.md`, mais o que se
  arrumou acima); as specs que escreveu (a linha delas em «Specs por
  implementar»); e as decisões e os testes que surgiram nela. Só isto vai
  para «O que espera por ti» e «O que espera por mim», incluindo as entradas
  de «Por confirmar no terreno».
- **De outras sessões** — tudo o resto, haja ou não uma sessão viva com ele
  (spec 022). Vai para a secção «O que falta de outras sessões» do
  relatório, por tipo:
  1. **PRs abertas** que não são desta sessão (`gh pr list --state open`):
     número, título curto e, quando há, se está à espera de merge ou com o
     CI vermelho;
  2. **É a tua vez** — as entradas da secção 1 do quadro que não são desta
     sessão;
  3. **É a minha vez** — as entradas da secção 2 do quadro que não são desta
     sessão;
  4. **Specs por implementar** — as linhas que não são desta sessão, como
     estão no quadro, com as US que faltam.

  Cada item leva a sessão que o tem, com o nome e o estado
  (`SKILL 2 🔵 PR aberto`), ligada como manda a regra «Números no chat» do
  hook de arranque (specs 016 e 052): `list_sessions` com `mine: true` e, em cada
  sessão viva, a branch (`get_session`, `current_branches`) contra a branch
  da PR ou o número da spec nos commits, ou a tag `lancado-por` com o item no
  prompt. Sem ligação certa, `(sem sessão)`; sem dar para saber (ferramenta
  sem acesso ou com erro), `(sessão por apurar)`. Nunca um palpite.
  «Por confirmar no terreno» de outras sessões não entra aqui: só se conta,
  no `M` da linha «O resto».
- **⚠ Parece feito** — sobre o **quadro todo**, o cruzamento com o git do
  passo 2 do `/metodo:pendentes` (os passos estão escritos lá, não aqui). Cada
  entrada que bate com trabalho integrado vai para o relatório com o commit ou
  a PR que o mostra, e pergunta-se se sai, em escolha múltipla. Não se tira sem
  resposta. As que ele mandar tirar saem num commit `docs:`, pelo caminho de
  «Escrever em `docs/`», abaixo.
- **Specs por implementar** — as desta sessão vão para «O que espera por
  mim»; as outras, para «O que falta de outras sessões».
- **O resto** — só se conta: pendentes (quantos são «Por confirmar no
  terreno») e ideias por trabalhar (`docs/ideias.md` ou equivalente). Não
  apagar ideias por iniciativa própria — descartar é decisão dele.

**O que sobra desta sessão** — nas issues, o que nasceu sozinho (secção 3)
e vai na linha final; nos ficheiros, a lista para a pergunta do fim: os testes no
terreno (os «Depois do merge, testar» das PRs desta sessão), as decisões dele
por tomar, e o trabalho do Claude planeado ou a meio. Só o que ainda **não**
está no quadro; cada item com detalhe suficiente para se retomar sem esta
conversa, e com a secção onde entraria (por de quem é a vez, como manda o
`/metodo:em-curso`).

Num repo com `docs/ideias/` (spec 019):

- **Anexos órfãos** — os ficheiros de `docs/ideias/` a que nenhum `.md` de
  `docs/` aponta. Encontram-se como diz a secção «Anexos» do
  `/metodo:ideia` (`ideias.py orfaos`, sem `--apagar`). Se os há, vão para o
  relatório com quantos são, e pergunta-se em escolha múltipla se se apagam.
  Com o sim, `ideias.py orfaos --apagar` e um commit `docs:`, que segue
  pelo caminho de «Escrever em `docs/`», abaixo.

Num repo com `docs/ideias.md`:

- **Linhas fora do formato** — `python3 <plugin>/hooks/ideias.py validar`,
  corrido dentro do repo (`<plugin>` é a pasta dois níveis acima desta
  skill, como no `gastos.py`), o ficheiro todo,
  antigas incluídas. O formato está na secção «Formato do `docs/ideias.md`»
  do `/metodo:ideia`. Se há linhas fora dele, vão para o relatório e
  pergunta-se em escolha múltipla se se corrigem. Com o sim, corrigem-se num
  commit `docs:`, que segue pelo caminho de «Escrever em `docs/`», abaixo.

Se não existir nenhum destes ficheiros, saltar a secção em silêncio; não criar
um só para ter o que arrumar.

### Escrever em `docs/`: direto na `main`

Decisão dele, 2026-11-29 (spec 027). **Todos** os commits `docs:` que o fecho
faz depois das respostas dele — os itens escolhidos para o quadro, as entradas
feitas que saem, as «⚠ parece feito» que ele mandou tirar, os anexos órfãos
apagados, as linhas do `docs/ideias.md` corrigidas — vão direto para a `main`,
sem PR de docs, **mesmo com a PR da sessão aberta**. A PR da sessão fica como
estava; nunca se escreve na branch dela o que é do quadro.

1. **Só `docs/`.** Antes do push confirma-se pelos ficheiros do commit
   (`git diff --name-only origin/main HEAD`): se algum está fora de `docs/`
   (critério da spec 013), este commit **não** segue este caminho — vai pela
   PR da sessão, como antes.
2. **Em cima da `main` acabada de buscar, numa árvore à parte**, sem mexer na
   branch nem nos ficheiros da sessão:

   ```bash
   principal=$(gh repo view --json defaultBranchRef --jq .defaultBranchRef.name)
   git fetch origin "$principal"
   arv=$(mktemp -d)/docs
   git worktree add --detach "$arv" "origin/$principal"
   # … editar em $arv só dentro de docs/ e commitar lá (convenção `docs: …`)
   git -C "$arv" push origin HEAD:"$principal"
   git worktree remove --force "$arv"
   ```

3. **Corrida com outras sessões.** Se a `main` recusar por não ser
   fast-forward: `git fetch`, `git -C "$arv" rebase origin/<principal>`,
   outra vez, até 3 tentativas. Num conflito no quadro de pendentes ou no
   `docs/ideias.md`, ficam as linhas que as outras sessões já tiraram ou
   acrescentaram, e por cima a mudança deste fecho.
4. **Plano B — a proteção da `main` recusa o push** (ruleset, check
   obrigatório, «protected branch»; não confundir com o não-fast-forward):
   branch `docs/<assunto>`, PR de docs como antes, espera pelo CI dela e
   **faz o merge** quando ficar verde, com o método que o repo usa e a branch
   apagada a seguir. Não pergunta: é só `docs/` e já foi decidido.
5. **Se o plano B também falhar** (CI vermelho, merge recusado), a PR fica
   aberta e o fecho diz o que falhou e como corrigir. Essa PR **impede** de
   arquivar.
6. **Não se espera pelo CI da `main`** depois de um push direto: um commit só
   de `docs/` não compila nem publica nos repos que já filtram (spec 006).
7. Sem permissão de push na `main`, é o plano B.

## Num lançador: as sessões lançadas

Só quando o título desta sessão (`get_session` sem argumentos) contém
`LANÇADOR` (o fecho acrescenta `🏁 arquivar` ao fim, por isso não se procura
no fim). As sessões lançadas acham-se como no `/metodo:pendentes`:
`list_sessions` com `mine: true` e `get_session` em cada uma, ficando as com
a tag `lancado-por:<id desta sessão>`. De cada uma levanta-se, para a secção «Sessões lançadas» do relatório:
o nome com estado, o `status_bucket` (`get_session`), as PRs abertas e
integradas (`gh pr list`; num lançador de nuvem, onde `gh pr` é recusado,
`gh api repos/<dono>/<repo>/pulls`), o que já saiu do quadro (`docs/EM-CURSO.md`,
`docs/ideias.md`) e o que ficou por acabar. A secção abre com **«À tua
espera»**, como no `/metodo:pendentes`: uma linha por sessão que espera por ele,
pelo nome e com o quê, e uma por lote por fundir (`Lote A: fundir a #526`). Uma
sessão de um lote não tem PR própria (entregou a branch ao lançador): o que
conta é a PR do lote. Sessões ainda a trabalhar **não
impedem** de arquivar: informam, e a decisão é dele. O lançador não tem
worktree nem trabalho próprio, por isso costuma ser só esta secção.

## 4. Apresentar

Uma feature citada pelo número leva também o nome e a sessão que a tem
(`015 — versão do plugin no arranque (SKILL 2)`): regra «Números no chat»
do hook de arranque, specs 016 e 052.

A resposta a ele tem esta forma, e nesta ordem:

1. **Pode ou não pode arquivar** — uma frase, à cabeça, sem rodeios. O
   título da sessão só muda depois de toda a resposta (secção «5. O nome da
   sessão, no fim», abaixo). A pergunta do EM-CURSO não prende o veredicto:
   arquivar sem responder é resposta (não entra nada). Com itens, diz-se
   «pode arquivar; se quiseres algo no quadro, responde primeiro à pergunta
   do fim».
2. **O que espera por ti** — só o desta sessão: as PRs dela por fazer merge,
   as decisões dela e os testes no terreno dela. E as perguntas de arrumação
   que este fecho faz sobre o repo todo, porque é esta sessão que aplica a
   resposta: o **⚠ parece feito** do quadro todo, com a prova e a pergunta se
   sai, e os anexos órfãos e as linhas do `docs/ideias.md` fora do formato,
   com a pergunta se se apagam ou corrigem.
3. **O que fizemos** — em linguagem de negócio, não em nomes de ficheiros.
4. **Sessões lançadas** — só num lançador, como acima.
5. **Estado do projeto** — versão, CI, produção de pé ou não, branches apagadas.
6. **O que espera por mim** — só o desta sessão: os pendentes dela que **já
   estão** no quadro (os reescritos) e as specs que ela escreveu e ficaram
   por implementar, com as US que faltam. O que sobra e ainda não está no
   quadro só aparece na pergunta do fim (ficheiros) ou na linha final
   (issues), para não se mostrar duas vezes.
7. **O que falta de outras sessões** (spec 022) — o resto do quadro e as PRs
   de outras sessões, por tipo e com a sessão de cada item, como no passo 3:
   PRs abertas → É a tua vez → É a minha vez → No servidor (`vez:servidor`,
   spec 045) → Specs por implementar. Uma
   sub-categoria sem nada não aparece. O que é desta sessão nunca aparece
   aqui, e o que é de outras nunca aparece nas «espera por».
8. **O resto**, numa linha:
   `+N pendentes no quadro (M por confirmar no terreno) · K ideias por trabalhar — /metodo:pendentes`.
9. **Gastos da sessão**, numa linha — do que o `gastos.py sessao` devolve, só
   a % do plano e a comparação com a típica do repo, com o $ entre
   parênteses. Onde pesou, contexto, conselho e calibração só se a sessão
   custou bem mais do que a típica — e aí numa frase sobre porquê, tirada do
   que se fez, sem sermão.

10. **A pergunta do EM-CURSO** — só no regime dos ficheiros; a última coisa da
    resposta (abaixo). Nas issues não há pergunta: o que sobrou já nasceu.
11. **A linha final** — só depois de o que ele respondeu estar na `main`
    (push direto, ou o merge do plano B; spec 027): uma linha,
    `Entrou no quadro: <itens, curtos> — pode arquivar.` Sem nenhum item
    marcado (ou sem pergunta), `Não entrou nada no quadro — pode arquivar.`
    As outras arrumações vão na mesma linha, curtas
    (`saíram 2 anexos órfãos`). Se ainda **não pode** arquivar (a PR da
    sessão continua aberta ou vermelha, ou o plano B falhou), a linha diz
    porquê numa frase e o título não muda (passo 5).

Uma secção sem nada não aparece: nem o título, nem «Nada pendente».

### O que entra no EM-CURSO

**No regime das issues não há pergunta** (spec 045): o que sobra já nasceu
sozinho (secção 3), e a linha final diz o que entrou, com o número de cada
issue: `Entrou no quadro: #170 decidir X, #171 pull no servidor — pode
arquivar.` O resto desta secção é do regime dos ficheiros.

Decisão dele, 2026-11-15 (spec 021). Se sobrou alguma coisa desta sessão (passo
3), a resposta acaba a perguntar o que entra no quadro, com `AskUserQuestion`:

- Perguntas com `multiSelect`, uma opção por item: o que ele marca entra, o
  que não marca não entra.
- Até 4 perguntas por bloco, cada uma com até 4 itens (16 por bloco). Com
  mais, outro bloco a seguir. Cada pergunta junta itens do mesmo tipo quando
  der (testes, decisões dele, trabalho do Claude) e o cabeçalho diz qual é.
- Um item não marcado **desaparece**: não vai para o `docs/ideias.md` nem
  para lado nenhum. Um teste continua só na descrição da PR.
- **Sem resposta, não entra nada.** Só se escreve no `EM-CURSO.md` depois de
  ele responder; se arquivar sem responder, o quadro fica como estava.
- Com a resposta: os itens marcados vão para a secção certa do quadro, num
  commit `docs:` direto na `main`, pelo caminho de «Escrever em `docs/`»
  (passo 3) — mesmo com a PR da sessão aberta; não esperam pelo merge do
  código. Depois, uma linha a dizer o que entrou.

Sem nada que sobre, não há pergunta.

Ele **não tem terminal** (Remote Control). Nenhum passo do fecho é uma instrução
para ele executar: se envolve consola, é meu. O que é dele é decidir, ver
previews e responder ao que só ele sabe.

## 5. O nome da sessão, no fim

É a última coisa que o fecho faz: depois da resposta e, se o fecho fizer
perguntas no fim (o que vai para o EM-CURSO), depois de respondidas e de o que
delas sair estar na `main` — na mesma resposta que traz a linha final do passo
4. Se nesse momento ainda **pode** arquivar (por exemplo, não ficou uma PR por
fundir nem uma PR de docs aberta), numa sessão da app (há o MCP
`claude-code-remote`): lê o título com `get_session` e, se for o nome da
regra dos nomes (ÁS, MONEY 2…), com ou sem estado (💡 triagem, 🐞 bug,
🔨 US, 🔨 US<n>/<m>, 🔍 revisão, 📦 entregue (sessão de lote, que só se
arquiva com a PR do lote na `main`), 🧩 a juntar (lançador), 🔴 CI vermelho, 🔵 PR aberto, 📄 PR docs,
🧪 testar, ✅ merged, ✅ docs merged, 🏁 arquivar, e os de antes: 🔴 CI docs,
📝 docs feitos, 🚀 deploy, ⚫ fechado), muda-o com `set_session_title` para
`<nome> 🏁 arquivar`. Se o título acaba em `⏩` ou `⏸` (o modo de uma sessão
lançada para uma ideia, depois do estado ou sozinho a seguir ao nome), o
símbolo conta como parte do título da regra e mantém-se: `<nome> 🏁 arquivar ⏩`.
Se não pode, o título não muda. Um nome dado à mão não
se mexe. Não se menciona na resposta.

O `🏁 arquivar` é a **última** mudança de título da resposta. Se o hook do
estado da sessão pedir outro estado por causa do push do próprio fecho (para
a `main`, ou o merge do plano B), esse pedido segue-se primeiro e o
`🏁 arquivar` fica por cima.
