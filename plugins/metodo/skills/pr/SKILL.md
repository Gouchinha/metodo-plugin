---
name: pr
description: O que se faz antes de abrir uma PR — npm run ci, /code-review ao diff, lacunas de verificação, /security-review quando toca em autenticação, tokens, MCP ou dados de fora, o que fazer com o que a revisão aponta, e a descrição com o que testar depois do merge. Usar sempre antes de abrir uma PR ou de a dar por pronta, ao receber achados de uma revisão, e quando ele disser que fez merge.
---

# Antes de abrir uma PR

> **Outro agente:** sem `AskUserQuestion`, pergunta no chat, numerada; sem os hooks do plugin, corre à mão a verificação (o árbitro `Verificar:` do `AGENTS.md`) antes do push.

**Um push por US, e só verificado** (spec 039). Até aqui os commits ficam
locais: o primeiro push da branch só sai depois do passo 1 (verificação
completa) a passar, não antes. Cada push para a branch de uma PR é uma CI
inteira nos runners; uma PR com cinco pushes paga cinco. Depois de aberta, os
pushes seguintes são só os das correções da revisão ou da CI, e cada um sai
verificado também. O guarda que o impõe (marcador por árvore, bloqueia o push
sem verificação) é a spec 033, US3.

**A versão** (modelo único, `/metodo:release`): sobe dentro da PR, e o merge
dele é o lançamento; o Claude nunca cria tags nem faz commits de versão na
`main`. Fora de lote, e num repo cujo workflow já tem o job `tag`, a sessão
sobe-a como **último commit** antes da PR (`chore: versão X.Y.Z`, com
`python3 ../../versao.py subir`, por cima da `main` atualizada), e a
verificação do passo 1 corre depois dela (a subida muda a árvore, e a
verificação é por árvore). **Numa sessão de lote ninguém sobe: sobe o
lançador, ao juntar.**

**O workflow dos testes no terreno** (spec 063), antes da verificação do passo
1: `python3 <plugin>/pendentes.py instalar <raiz do repo>` (`<plugin>` é a pasta
dois níveis acima desta skill). Se disser `instalado` ou `atualizado`, o
workflow `.github/workflows/pendentes.yml` vai num commit próprio,
`ci: workflow pendentes, spec 063`, dentro da PR, **antes do commit da versão**
(a versão é sempre o último commit), e a descrição diz-o numa linha. A própria
PR já estreia o workflow: o `pull_request: closed` lê o workflow do commit do
merge, por isso os testes desta PR já nascem como issues. Com `já em dia` ou
`regime dos ficheiros`, não há nada a commitar.

1. **A verificação do repo** (spec 033), e ver passar. Onde corre decide o
   quanto:
   - **no servidor**, pela fila da máquina (a partir da pasta desta skill,
     `../../hooks/fila.sh <comando>`; o CPU é partilhado), num repo com o
     script `verificar:local` no `package.json`: `fila.sh npm run
     verificar:local` (lint, tipos e testes do que mudou). A suite inteira e o
     `build` correm na CI, não aqui; sem o script: `fila.sh npm run ci`, ou
     `fila.sh scripts/verificar.sh` (no claude-kit). É o que o CI corre, pela
     mesma ordem;
   - **numa sessão de nuvem** (o CPU é da sessão): antes do push, `git fetch` e
     `git merge origin/main`, e a verificação que **o repo declara** para a
     nuvem: a linha `Verificação na nuvem: <comando>` do `CLAUDE.md` (ou
     `AGENTS.md`), se existir, corrida **pela fila** (`fila.sh <comando>`, que no
     contentor não espera por ninguém e deixa o marcador que o guarda do push
     confere). **Sem essa linha, ou se a suite completa não corre no contentor
     por causa do AMBIENTE (base de dados, locale, binários) e não do código**,
     a sessão **não a repete em ciclo**: corre pela fila o lint, os tipos e os
     testes do que mexeu, faz o push, e **a CI do GitHub é o árbitro**. No
     máximo duas tentativas da suite completa. A descrição da PR (ou o resumo
     para o lote) diz o que não correu localmente e porquê. **Nunca mais de uma
     US por empurrar**: o contentor é efémero, e depois de cada US verificada
     há push.

   Passar pela fila deixa o marcador que o hook do `git push` confere (US3 da
   033): sem ele, um push com código é bloqueado. O `AGENTS.md` (ou `CLAUDE.md`, num repo que ainda não converteu) de um repo com
   `verificar:local` diz numa linha o que ele cobre e o que fica só para a CI.

   **O primeiro push recusado por causa do nome** (spec 049): há sessões de
   nuvem que só podem empurrar para a branch que a app lhes deu. Se o primeiro
   push de uma branch renomeada for recusado por isso, na raiz do repo
   `python3 <plugin>/branch.py voltar` (`<plugin>` é a pasta dois níveis acima
   desta skill; repõe o nome original), push outra vez, e a
   descrição da PR (ou o resumo para o lote) diz porquê.
2. **`/code-review`** ao diff da branch.
3. **`/security-review`** também, quando a mudança toca em autenticação,
   tokens, MCP ou dados vindos de fora. Acaba a pedir que a resposta final
   seja só o relatório — isso vale para o relatório, **não fecha o turno**:
   escreve-se o relatório e segue-se, na mesma resposta, para os passos 5 e
   6 até a PR estar aberta ou atualizada. Se for preciso uma decisão dele,
   pergunta-se com `AskUserQuestion`; se ainda falta o sub-agente das
   lacunas, espera-se por ele. Um hook Stop do plugin não deixa parar ali uma
   vez; quando foi ele a pedir a revisão, pode parar no relatório.
4. **Lacunas de verificação** — quando a mudança altera comportamento (não
   numa PR só de docs; um guarda novo — hook, lint, CI — conta, porque o que
   interessa é se ele apanha mesmo): um sub-agente Sonnet (trabalho sobre
   código, pela regra dos modelos do `~/repos/CLAUDE.md`) segue as instruções
   de `lacunas.md` (ao lado deste ficheiro).
   Lança-se em paralelo com o `/code-review`; recebe o intervalo do diff e o
   caminho da spec com as User Stories que a PR cobre. Responde a duas
   perguntas que o `/code-review` não faz: _se isto partisse onde é usado,
   algum teste dava por isso?_ e _o que os commits e a spec afirmam é
   verdade no código?_
5. O que sair da revisão corrige-se **na mesma PR**, ou a descrição diz porque
   fica — mas só depois de verificado (abaixo).
6. **Descrição da PR**:
   - o que muda e que User Stories cobre;
   - `Closes #N` por cada issue que a PR conclui (spec 040): a sub-issue `us`
     da US e, na última US, também a issue `spec`; um pendente `vez:*` que a PR
     resolve. A issue `spec` só leva `Closes` se não ficar nenhuma sub-issue
     aberta; senão leva `Refs #N` (spec 047). Sem issue, não se inventa uma;
   - os testes que entraram — e, onde não há teste automático, porquê e como
     se verificou à mão;
   - o que a revisão apontou (`/code-review`, lacunas, `/security-review`)
     e o destino de cada achado: corrigido, não se aplica, ou para depois;
   - num repo com previews, o link do **preview da PR** e **Antes do merge, testar no
     preview** — a secção abaixo;
   - **Depois do merge, testar** — a secção abaixo;
   - a linha **Merge:** («Merge automático (spec 042)», abaixo): «Merge:
     automático quando a CI passar» ou «Merge: teu — <motivo>».
7. Se o `AGENTS.md` (ou `CLAUDE.md`, num repo que ainda não converteu) do repo tiver regras próprias para PRs (links de preview,
   migrations em staging), aplicá-las também.
8. **Depois de abrir a PR**, o merge: «Merge automático (spec 042)», abaixo.

## Merge automático (spec 042)

Corre-se depois de abrir a PR, e só se `escolhas.py efetivo merge` (a partir da
pasta desta skill, `../../escolhas.py`, com os `--sessao` da sessão) disser
`automatico`. Vale para qualquer PR que a sessão abra, também a PR de docs de
uma sessão `ciclo`. Com `dele` (ou sem valor), nada disto se faz e a linha da
descrição diz «Merge: teu — merge: dele».

1. `../../merge.py pode <pasta> origin/main`, com `--seguranca` se o passo 3
   pediu o `/security-review`. Responde `automatico` ou `dele: <motivo>` (tem
   preview, toca em segurança). Com `dele`, o merge é dele e a descrição leva
   «Merge: teu — <motivo>».
2. Com `automatico`, a verificação dos pré-requisitos (abaixo) e, se passar,
   `enable_pr_auto_merge` (MCP do GitHub) com `merge_method: "MERGE"` (merge
   commit, o da casa) — ou, **na nuvem e em qualquer sessão sem essa
   ferramenta**, o `gh api` («Sem a ferramenta MCP: `gh api`», abaixo). A descrição leva
   «Merge: automático quando a CI passar»; se falta um pré-requisito,
   «Merge: teu — <motivo>».
3. Depois de ligar, `subscribe_pr_activity`. CI vermelha corrige-se como
   sempre: o auto-merge espera. Quando o GitHub funde, responde-se como em
   «Quando ele faz merge» (a lista «Depois do merge, testar», com o estado do
   deploy).
   **Efeitos do merge (spec 048):** uns minutos depois do merge (com
   `send_later`, ou quando o evento do merge acordar a sessão), corre
   `../../efeitos.py verificar <dono>/<repo> <N> --disparar`: confere que a CI da
   `main` e os testes no terreno (Pendentes) correram e volta a dispará-los uma
   vez se faltarem. Se não sair 0, outra vez uns minutos depois, com `--issue`
   (abre a issue `vez:minha` do que continua em falta, sem duplicar). Uma CI
   vermelha não se redispara: trata-se como qualquer CI vermelha. Na resposta
   depois do merge, uma linha: «Efeitos do merge: CI e Pendentes ok», ou o que
   faltou e a issue aberta. A linha «Pendentes: a PR não disse o que testar»
   (ou «o repo não tem o workflow pendentes») não é falta, mas diz-se na
   resposta depois do merge (spec 063).
4. Se ele disser «não fundas» ou «quero ver antes»: `disable_pr_auto_merge` (ou
   o `gh api -X DELETE` abaixo), e a linha da descrição passa a «Merge: teu».
5. A sessão, a cada push numa PR com auto-merge ligado, volta a correr
   `../../merge.py pode <pasta> origin/main [--seguranca]`. Se der `dele`,
   `disable_pr_auto_merge` (ou o `gh api -X DELETE`) mesmo sem preview (um push que
   passe a tocar em segurança ou na CI), e a linha da descrição passa a «Merge: teu — <motivo>».
   Quando o hook do preview avisar que o preview desligou o auto-merge (a PR
   ganhou código num repo com previews), a linha passa a
   «Merge: teu — tem preview».
6. Nunca `merge_pull_request`: fundir é do GitHub (com a CI) ou dele.
7. Sempre `merge`, nunca squash nem rebase: o squash da #176 fundiu sem disparar a CI nem o Pendentes (a guarda `guarda-merge-commit.py` nega).

### Sem a ferramenta MCP: `gh api` (a nuvem)

As sessões de nuvem não têm `enable_pr_auto_merge` nem `disable_pr_auto_merge`, e
o `gh pr …` é recusado; o que existe é REST, pelo `gh api`. É a forma da nuvem
e de qualquer sessão sem a ferramenta MCP; os passos acima são os mesmos
(`merge.py pode`, os pré-requisitos, a linha «Merge:», o `subscribe_pr_activity`).
`<dono>/<repo>` e `<N>` são os da PR (`git remote get-url origin`).

- **ler a PR** (o `pull_request_read` do pré-requisito 1):
  `gh api repos/<dono>/<repo>/pulls/<N>` — o `mergeable_state` está no JSON
  (`gh api … --jq .mergeable_state`), e a cabeça da PR em `.head.sha`;
- **a proteção da `main`** (pré-requisito 2) lê-se por aqui, porque o `gh api`
  funciona na nuvem: os dois comandos `gh api … | ../../merge.py protecao`;
- **ligar**: `gh api -X PUT repos/<dono>/<repo>/pulls/<N>/ccr/auto_merge -f merge_method=merge`
  (`merge` é o merge commit, o da casa);
- **desligar**: `gh api -X DELETE repos/<dono>/<repo>/pulls/<N>/ccr/auto_merge`.

Se o `gh api` falhar ao ligar (HTTP 4xx, com a mensagem do GitHub em JSON ou
em `gh: …`), passa-se essa mensagem tal como veio ao
`../../merge.py erro-ao-ligar "<mensagem>"`, e não se tenta outra vez.

### Antes de ligar: os pré-requisitos

Só se liga com o merge **bloqueado à espera** de um check da CI. Sem isso,
ligar fundiria sem CI.

1. Antes de ligar, lê-se a PR (`pull_request_read`, ou `gh api
   repos/<dono>/<repo>/pulls/<N>`; o `mergeable_state`) e o estado do check da CI do repo na cabeça
   (`verificar` no claude-kit): `pendente`, `sucesso`, `falhou` ou `ausente`.
   `../../merge.py prerequisitos <mergeable_state> <estado>`; só com `liga` se
   liga. Mesmo logo a seguir a abrir a PR o GitHub pode ainda não ter
   calculado o estado (`unknown`), ou a CI ainda não arrancou (o check
   `ausente`): num caso e noutro espera-se um pouco e lê-se outra vez, uma
   só vez, antes de concluir.
2. Onde houver `gh` com acesso à API (o servidor e a nuvem), confirma-se também, com os
   dois sítios onde o GitHub guarda o check obrigatório:
   `gh api repos/<dono>/<repo>/branches/main/protection | ../../merge.py protecao`
   (proteção clássica) e
   `gh api repos/<dono>/<repo>/rules/branches/main | ../../merge.py protecao`
   (rulesets; a clássica dá 404 num repo que só usa rulesets). Basta um dizer
   `obrigatorio` para passar; `dele` só se os dois disserem `dele`.
3. Se o `enable_pr_auto_merge` (ou o `gh api -X PUT`) der erro:
   `../../merge.py erro-ao-ligar "<mensagem>"`, e não se tenta outra vez.
4. Em qualquer `dele`, o merge fica dele. A linha da descrição diz o que falta:
   «Merge: teu — falta ligar Allow auto-merge no repo» ou
   «Merge: teu — falta tornar o check da CI obrigatório na `main`» (o mesmo
   texto que o `merge.py` imprime; no claude-kit o check é o `verificar`). A
   sessão diz-lho no chat com o caminho nas definições do GitHub:
   - Settings → General → Pull Requests → Allow auto-merge;
   - Settings → Branches/Rules na `main` → Require status checks to pass, com o
     check da CI.

   Não se cria entrada no quadro por PR: os passos dele já estão no «É a tua
   vez» do `docs/EM-CURSO.md`.

## Sessão de um lote: sem PR (spec 037)

Com `pr: unica` (o `/metodo:lancador` põe `--lote` no prompt), **toda a sessão
lançada que escreve código** entrega a branch ao lançador e **não abre PR**: a
ideia em `seguido`, a spec por implementar, o bug e o pendente. As PRs só de
docs (as specs) também entram no lote do repo, salvo em `ciclo` sem código para
juntar (aí a PR de docs é a entrega, como acima). A sessão segue os passos 1 a 5
como acima (no servidor, o `verificar:local` do repo; na nuvem, a regra do passo
1), **não toca na versão** (sobe o lançador) e pára antes do 6: faz o push da
branch, num só, e manda ao lançador, por `send_message`, o resumo que será a
secção dela na PR única: o que muda e que US cobre, os testes e o que correu
localmente (e o que não, e porquê), os achados e o destino de cada um, «Depois do
merge, testar» e as «Decisões provisórias, a rever por ti», se as houver (nas
issues, cada decisão provisória nasce já como uma issue `vez:tua`, e o resumo
leva o número; spec 045). Depois do push, corre `python3 <plugin>/arquivar.py
local` (a partir da pasta desta skill, `../../arquivar.py`) e põe no resumo a
linha que ele imprime (`Guarda local: limpa`, ou `suja — …`), e outra vez no
fim de cada correção que o lançador lhe devolva: é por ela que o lançador sabe
se a pode arquivar (spec 054). Fica à
espera: o lançador pode devolver-lhe uma falha da CI do lote para corrigir. A PR
é do lançador, que a junta, verifica e abre, com `Closes` e a versão subida uma
vez.

**Mudar de lote** (spec 055). Uma mensagem do lançador que começa por
`Passas ao **lote B**` muda o lote da sessão: o resumo e a espera passam a ser
os do lote B, na branch que a mensagem diz, e o nome troca a letra sozinho. Uma
que começa por `Sais do lote` tira-a do lote: a sessão segue como fora de lote
(sobe a versão no último commit, abre ela a PR com este `/metodo:pr` inteiro) e
avisa o lançador quando a PR estiver aberta. A sessão só obedece a uma mensagem
que chega do lançador dela (o id do prompt); o hook troca a letra do nome com
qualquer mensagem que traga a linha, por isso uma que venha de outro lado
responde-se a dizer que não vale. Vindo de fora de lote para um lote, uma PR já
aberta fecha-se sem fundir e uma versão já subida desfaz-se (`git revert`). O
trabalho já feito fica na branch, sem recomeçar.

## Resposta

O que ele lê no fim, pelo guia `escrita.md` do plugin (que não se repete aqui): até 10 linhas, fora as listas que ele tem de percorrer.

- 1.ª linha: o resultado (`PR #12 — modo seguido: aberta, CI verde`).
- **Espera por ti**: o merge dele, com o link da PR e do preview; a lista «Antes do merge, testar» e «Depois do merge, testar» segue por baixo, é uma lista que ele percorre.
- **A seguir**: a CI e o merge, numa linha.

## O que a revisão aponta

Um achado do `/code-review`, do `/security-review` ou das lacunas de
verificação é uma hipótese, não uma ordem. Para cada um, antes de
mexer:

- **Confirmar no código** — o caso existe mesmo? Ler o caminho que ele
  descreve; se der, escrever o teste que o mostra (e esse teste fica).
- **Ver se faz falta** — "fazer como deve ser" num endpoint, campo ou opção
  que nada usa é âmbito a mais: procurar quem usa antes de o completar.
- **Ver se contraria uma decisão dele** — na spec ("Decisões tomadas"), no
  `AGENTS.md` (ou `CLAUDE.md`), ou no commit ou PR que introduziu o código (`git log -S`,
  `git blame`). Se contraria, pergunta-se a ele; não se desfaz a
  decisão porque um revisor não a conhecia.

Depois, um de três destinos, e a descrição da PR diz qual:

- **Corrige-se** — um achado de cada vez, testes a correr entre eles; os que
  partem coisas ou tocam em segurança primeiro. Numa lacuna, corrigir é
  escrever o teste que faltava, e vê-lo falhar com a avaria que o achado
  descreve.
- **Não se aplica** — com o motivo técnico (o caminho não existe, já está
  validado noutro sítio, contraria a decisão X).
- **Fica para depois** — vira uma issue `ideia` (repo sem `docs/EM-CURSO.md` nem `docs/ideias.md`)
  ou uma linha do `docs/ideias.md` (formato da secção «Formato do
  `docs/ideias.md`» do `/metodo:ideia`), com a referência, ou fica para a
  pergunta do fim do `/metodo:fecho` (regime dos ficheiros). Nas issues, se é
  trabalho para depois e não uma ideia, nasce já como `vez:minha` (spec 045).

Se um achado não se percebe, ou não dá para verificar sem algo que não
temos, diz-se isso — não se aplica às cegas. E sem cerimónia: nada de "boa
observação!"; diz-se o que mudou ou porque não muda.

## Antes do merge, testar no preview

Nos repos com previews (os managers e quem tiver um `previews.json`, specs
012 e 023), cada PR de código tem o seu preview:
`https://pr-<N>.<app>test.gouchinha.me`, com uma base de dados só dela (cópia
da SQLite de dev, ou um PostgreSQL próprio) e só as variáveis que a declaração
deixa passar. Arranca sozinho ao abrir
a PR **no servidor** (o hook) e é refeito a cada push; o hook dá a URL à
sessão, e um comentário do preview na PR diz quando está no ar, ou se falhou
(com o fim do log). **Numa sessão de nuvem** quem quer preview põe a label
`preview` na PR (`gh api -X POST repos/<dono>/<repo>/issues/<N>/labels -f
'labels[]=preview'`, ou o MCP do GitHub): o relógio do servidor apanha-a de 5
em 5 minutos, venha a PR de onde vier, e o endereço aparece num comentário em
minutos. A descrição diz isso. Um preview que falhou corrige-se antes de dar a PR por pronta, como um
CI vermelho.

A descrição leva o link e uma lista no mesmo formato da de baixo (o quê, como,
onde), para ele ver no telemóvel **antes** do merge. Fica para "Depois do
merge, testar" só o que o preview não mostra: os dados reais e as
integrações de saída (Telegram, Nextcloud, email, CalDAV, escrita no Firefly
III).

## Depois do merge, testar

Os testes automáticos dizem que o código faz o que eu pensei; isto é para ele
ver, na app a sério, que faz o que ele queria. Na descrição da PR, uma lista
curta com três coisas por ponto:

- **O quê** — o comportamento, em linguagem de quem usa a app, não o nome do
  ficheiro ("o ponto de encontro aparece no convite", não "`Convite.svelte`").
- **Como** — os passos, do primeiro toque ao resultado que deve ver, e o caso
  que antes falhava, se for um bug.
- **Onde** — o link direto para a página em produção e o dispositivo
  (telemóvel primeiro). Os endereços:

  | App               | Produção                               |
  | ----------------- | -------------------------------------- |
  | `asdecopos`       | `https://asdecopos.app`                |
  | `moneymanager`    | `https://moneymanager.gouchinha.me`    |
  | `habitmanager`    | `https://habitmanager.gouchinha.me`    |
  | `bookmanager`     | `https://bookmanager.gouchinha.me`     |
  | `playlistmanager` | `https://playlistmanager.gouchinha.me` |
  | `gymmanager`      | `https://gymmanager.gouchinha.me`      |

  Se o `AGENTS.md` (ou `CLAUDE.md`, num repo que ainda não converteu) do repo disser outro endereço, ou houver preview antes do
  merge (os de staging no `asdecopos`), vale esse.

Só o que muda para ele. Uma PR interna (ferramentas, refactor) diz "nada a
testar na app" em vez de inventar passos.

Esta lista vive na descrição da PR e no relatório do fecho, numa secção com o
título «Depois do merge, testar» e um ponto por item da lista (`- …`). **Nas
issues** (spec 045), o workflow `pendentes` cria no merge uma issue
`vez:terreno` por ponto (o `/metodo:pr` leva-o aos repos que ainda não o têm,
spec 063): a sessão não as cria, e numa PR interna escreve-se
«nada a testar na app» para não nascer nenhuma. Numa PR que fecha mais de uma
issue (um lote), cada ponto acaba com a issue de onde vem, `(#M)`: só contam as
referências entre parênteses (um `#2` solto num passo é um número, não uma
issue); o workflow põe-na no teste como «Issue de origem», e a versão sai do commit
`chore: versão` (spec 063). **Nos ficheiros**, não vai para
«Por confirmar no terreno» do `docs/EM-CURSO.md`, nem ao abrir a PR nem quando
ele faz merge: só entra se ele a marcar na pergunta do fim do `/metodo:fecho`
(spec 021).

**Quando ele faz merge** — diz que fez, ou o hook de arranque diz que a
branch está toda na main e `gh pr list --state merged --head <branch>` o
confirma (na nuvem, onde `gh pr` é recusado:
`gh api "repos/<dono>/<repo>/pulls?state=closed&head=<dono>:<branch>"`, com `merged_at`) — responde-se com essa lista, já com o estado real do
deploy (o passo 6 do `/metodo:release`): se a versão nova ainda não está no ar,
dizer quando estará, não mandá-lo testar o que ainda é o código antigo.
Se o merge foi automático, confere-se também que os efeitos correram
(`../../efeitos.py`, «Efeitos do merge (spec 048)» no passo 3 do «Merge
automático»).

## Perguntas a ele

Antes de cada `AskUserQuestion` (aqui ou em qualquer outro passo), as perguntas
desse bloco escrevem-se primeiro no chat, no mesmo turno (spec 025):

- perguntas numeradas (`1.`, `2.`), na ordem do seletor, cada uma numa linha
  própria, com o número e a pergunta a negrito (`**1. Onde guardamos…?**`);
- opções por letra com o número da pergunta (`1a.`, `1b.`), na ordem do
  seletor, **cada uma na sua linha**, por baixo da pergunta, a recomendada
  marcada `(recomendada)` e uma descrição curta;
- cada pergunta leva sempre (spec 059): o que se decide, o item pelo nome (não
  só o número), porque se decide agora e, na descrição de cada opção, o que ela
  muda;
- no fim, uma linha: pode responder no seletor ou aqui, por exemplo «1a, 2b»;
  «não percebi a 2» ou «decide tu» também valem.

Nunca num parágrafo corrido: no telemóvel não se lê. Assim:

```
**1. Onde guardamos as respostas ditadas?**
1a. No transcript (recomendada) — lê-se depois
1b. Num ficheiro — docs/respostas.md

**2. Quem pode responder no chat?**
2a. Só ele — a pessoa da sessão
2b. Qualquer um — também sub-agentes

Podes responder no seletor ou aqui, por exemplo «1a, 2b»; «não percebi a 2» ou «decide tu» também valem.
```

Logo a seguir abre-se o seletor com as mesmas perguntas e opções, pela mesma
ordem: a lista não o substitui. Com vários blocos seguidos, cada um vem
listado antes do seu seletor. O seletor abre sempre; se a lista não
estiver no chat, um hook do plugin junta um lembrete.

Se ele fechar o seletor e responder no chat, essa resposta vale como a do
seletor: lê-se «1a, 2c» como as opções e o texto livre como «Other».

Como se leem as respostas (spec 059), no chat ou no «Outra» do seletor:

- «não percebi» (ou «não percebo», «não entendi», «explica melhor»): guardam-se
  as respostas às outras perguntas; reescreve-se só a que ele não percebeu, com
  mais contexto, e volta a perguntar-se como na triagem (lista e seletor);
- «decide tu»: vale a opção recomendada, como decisão provisória; diz-se numa
  linha qual foi e entra em «Decisões provisórias, a rever por ti» (na spec e no
  resumo da PR ou do lote);
- uma resposta parcial («1a, 3b, 2 não percebi») guarda as respondidas.

Toda a pergunta a ele, em qualquer passo (spec, bug, US, lançador, lote), vai
assim: lista numerada e seletor. Uma pergunta solta no fim da resposta, sem
seletor, é recusada por um hook (spec 056).

## Guardas

Não se contorna um guarda (`--no-verify`, desligar um teste) para destrancar o
trabalho. Se ele está a apanhar algo que não devia, corrige-se o guarda e diz-se
qual foi a mudança. `--no-verify` é uma decisão, não um esquecimento.
