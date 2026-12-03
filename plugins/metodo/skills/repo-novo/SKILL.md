---
name: repo-novo
description: Criar um repo novo pronto para o método — repo privado no GitHub, CLAUDE.md, .claude/settings.json com o plugin metodo, previews.json, script ci e workflow (com a tag da versão), labels e primeiro push — e acabar com a lista do que só ele pode fazer. Corre no servidor e numa sessão de nuvem, com o mesmo resultado no repo. Usar quando ele disser "repo novo", "criar repo" ou chamar /metodo:repo-novo <nome>.
---

# Repo novo

> **Outro agente:** sem `create_session` nem `AskUserQuestion`, não lanças a sessão no servidor: põe o clone e o `claudeup` na lista dele (`--servidor dele`); pergunta no chat, numerada.

Spec 030. A skill faz o que o Claude consegue e acaba com uma lista do que é
dele. A parte mecânica (os ficheiros) é o `../../hooks/repo-novo.py`, a partir
da pasta desta skill; o resto são comandos `gh` e `git` que se leem abaixo.
Corre em dois sítios, com o mesmo resultado no repo: o **servidor** (`gh` e
`~/repos`) e uma sessão de **nuvem** (onde só o `gh api` fala com o GitHub:
`gh repo`, `gh pr`, `gh project` são recusados). Os passos que diferem têm
uma variante para cada.

## 1. Em que sítio estou

`python3 ../../hooks/repo-novo.py ambiente`. Escreve `sitio: servidor` ou
`sitio: nuvem` (e sai 0); guardar o sítio, que o resto da skill usa. Se sair
≠ 0, **dizer o que ele escreve** (não há `gh`, ou não é o servidor nem uma
sessão de nuvem) e parar.

## 2. O que não se vê

O nome vem do pedido (`/metodo:repo-novo <nome>`; sem nome, perguntar-lho em
texto). Antes de criar, escrever as perguntas no chat e abrir o seletor
(`/metodo:pr`, «Perguntas a ele»), só com o que não se vê:

1. O repo é **web ou serviço**, ou não? (Se for, o passo 3 escreve também o compose.)
2. Tem **ambiente de testes em compose**? (os previews; só se for web ou serviço.)
3. Só num serviço: usa **PostgreSQL**, **Redis**, os dois ou nenhum? (multi-seleção.)

Num serviço, pedir também, em texto, a **porta de produção** (a que o NPM vai
usar; `testes.porta` sai dela mais 100).
E uma linha, em texto, para o `CLAUDE.md`: o que é o repo. Sem resposta, não se
inventa — perguntar.

## 3. Criar e escrever a base

Cada passo salta o que já existe e di-lo (corrida duas vezes não duplica nada).

**No servidor** (tudo em `~/repos`):

1. Se `gh repo view Gouchinha/<nome>` não existir:
   `gh repo create Gouchinha/<nome> --private --clone`. Se existir, dizer
   «o repo já existe». Se a pasta `~/repos/<nome>` não existir, `gh repo clone`.

**Na nuvem:**

1. Se `gh api repos/Gouchinha/<nome>` responder, dizer «o repo já existe»;
   senão, `gh api user/repos -f name=<nome> -F private=true` (privado).
2. Juntar o repo à sessão com `mcp__claude-code-remote__add_repo`
   (`owner: Gouchinha`, `repo: <nome>`, `access: push`) e clonar com o
   comando que ele devolve; depois `register_repo_root`. Sem o clone não há
   onde escrever a base. Daqui em diante `<raiz>` é a pasta **onde o clone
   ficou** (o pai da pasta `<nome>`), e leva-se a `--raiz <raiz>` do passo
   seguinte.

Nos dois sítios:

2. `python3 ../../hooks/repo-novo.py base <nome> --descricao "<o que é>"` (na
   nuvem, com `--raiz <raiz>`). Escreve o
   `CLAUDE.md` (o que é, as regras numa linha cada, a linha das issues e das
   labels da 040), o `.claude/settings.json` (marketplace `gouchinha` e
   `metodo@gouchinha`, que serve o servidor; com a entrada `Stop` só enquanto o
   plugin ainda não traz o `verificar-fim.sh`, spec 036), o `previews.json`
   (`"tipo": "nenhum"`), o `package.json` (script `ci` e `version`) e o
   workflow com `runs-on: ${{ fromJSON(vars.RUNNER_LABELS || '["ubuntu-latest"]') }}`
   e dois jobs: `verificar` e `tag` (só em push para a `main`, depois do
   `verificar`: lê a versão do `package.json` e, se a tag `X.Y.Z` ainda não
   existir, põe-na no commit que a trouxe; é o modelo 1a, a versão sobe dentro
   da PR e o merge é o lançamento). Escreve ao lado o workflow `pendentes`
   (spec 045, gerado pelo `pendentes.py workflow`): comentar numa issue dele passa a
   vez ao Claude, e o merge de uma PR cria os testes no terreno. Cada linha da saída diz `criado`,
   `atualizado` ou `já existe, saltado`. Num
   **web ou serviço** (US4), acrescentar `--servico --porta <produção>` e, conforme
   as respostas, `--testes`, `--postgres` e `--redis`: escreve também o
   `docker-compose.yml` (a app e o Watchtower, que **não** atualiza a base de dados
   nem o Redis: ficam em `WATCHTOWER_DISABLE_CONTAINERS`), o `.env.example`, o
   `scripts/atualizar.sh` e, com `--testes`, o `testes.porta` (produção + 100) no
   `previews.json`. O `CLAUDE.md` do repo novo passa a dizer que **o MCP do
   serviço entra na mesma PR que o serviço** (`/metodo:mcp`): não se cria agora,
   porque ainda não há ações.
3. **Sem `docs/ideias.md` nem `docs/EM-CURSO.md`**: o estado vive em issues
   (spec 040). Correr o script das labels da 040 para o repo novo, que cria
   também a `preview` e fala só por `gh api`, por isso corre nos dois sítios:
   `scripts/issues-labels.sh Gouchinha/<nome>` do claude-kit (no servidor
   `~/repos/claude-kit`; na nuvem, se o claude-kit não estiver na sessão,
   juntá-lo com `add_repo` e clonar, ou a lista dele leva a linha das labels). **Project «Pendentes»**: no
   servidor, `gh project link <número> --owner Gouchinha --repo Gouchinha/<nome>`
   (o número vem de `gh project list --owner Gouchinha`); na nuvem **não se
   tenta** (Projects v2 é GraphQL) e a lista dele leva a linha
   (`--projeto dele`). No servidor, se o `gh` não tem o scope `project`, o passo
   vai para a lista dele também.
4. O primeiro commit e o primeiro push para a `main`: `git status --short`; se
   houver o que commitar, `git add -A`, um commit
   `chore: base do repo (spec 030)` e `git push -u origin main` (um push só). Sem
   nada a commitar, dizer «a base já estava commitada». **Na nuvem**, se o push
   direto para a `main` for recusado: um repo vazio não tem `main` onde abrir
   uma PR, por isso criar primeiro um README pela API
   (`gh api -X PUT repos/Gouchinha/<nome>/contents/README.md -f message="chore: README" -f content=$(printf '# <nome>\n' | base64)`),
   `git fetch`, pôr o commit da base por cima (`git rebase origin/main`), `git push -u origin
   HEAD:base-do-repo` e abrir a PR com
   `gh api repos/Gouchinha/<nome>/pulls -f title="chore: base do repo (spec 030)" -f head=base-do-repo -f base=main -f body="…"`.
   Dizer na resposta que a base **está numa PR por fundir** (o merge é dele; é
   esse merge que faz o `tag` pôr a primeira tag).

## 4. O que o Claude ainda faz

1. **O que é do servidor** (clone em `~/repos/<nome>` e `claudeup <nome>`, que
   ativa o `claude-remote@<nome>` e, se o `previews.json` declara `testes`,
   monta o ambiente de testes). **O clone no servidor é sempre preciso**, mesmo
   num repo que não é web nem serviço e não precisa do `claudeup` para
   serviços: é por ele que o lançador da raiz e os previews veem o repo.
   - *No servidor*: se o `claudeup` está no `PATH` (US2: `claudeup/claudeup.py`
     do kit), corre-se `claudeup <nome>` (clona-o, se faltar). Se não está, ou
     falha (sem `sudo`, por exemplo), não se insiste: o comando vai para a
     lista dele, e diz-se porquê.
   - *Na nuvem*: lançar uma sessão curta no servidor. `list_environments`
     (`mcp__claude-code-remote__`), achar o ambiente de tipo bridge da raiz
     (`gouchinha-server:repos:<código>`), e `create_session` com esse
     `environment_id`, `model: "sonnet"`, um `title` (`repo novo <nome>: clone e
     claudeup`) e um prompt que se basta a si próprio: «No servidor: se
     `~/repos/<nome>` não existir, `gh repo clone Gouchinha/<nome> ~/repos/<nome>`;
     depois corre `claudeup <nome>`. Não mexas em mais nada. Acaba a dizer, em
     duas linhas, o que ficou feito e o que falhou (com a mensagem de erro).»
     Não se espera por ela: segue-se, e a lista dele pede para ver como acabou
     (`--servidor lancado`). Sem esse ambiente na lista, ou se o lançamento
     falhar, os comandos vão para a lista dele (`--servidor dele`).
2. **n8n**. Se o MCP do n8n está na sessão (na nuvem existe quando o conector
   está ligado), procurar o workflow que recebe as
   ideias (`search_workflows`, `get_workflow_details`). Se tem uma **lista de
   repos**, acrescentar-lhe `<nome>`, seguindo as instruções do próprio MCP
   (`get_user_preferences` antes de mexer, `validate_workflow` depois), e dizer
   o que mudou. Se o workflow descobre os repos sozinho, não há passo
   (`--n8n nao-se-aplica`). Sem o MCP na sessão, ou sem poder alterá-lo, o passo
   vai para a lista dele (`--n8n dele`, o valor por omissão).
3. **Ambiente de nuvem**: o repo novo não precisa de um ambiente próprio. Há um
   só, chamado exatamente `nuvem`, que serve todos os repos (o setup script,
   `scripts/nuvem-setup.sh` do claude-kit, prepara cada repo git que o
   contentor tem: PostgreSQL se o usa, `npm ci` se há `package-lock.json`). Só
   se confirma que existe, com o `list_environments` do `claude-code-remote`;
   se não existir, a lista dele leva a linha «criar o ambiente `nuvem`» (skill
   `lancador`, «O ambiente `nuvem`»). Nada se cria aqui.

### Merge automático ligado de origem

Pedido dele, 2026-12-01: todos os repos, e os futuros, com o merge automático
disponível (ligá-lo numa PR continua a ser a escolha `merge`, skill `pr`).
Nos dois sítios, depois do primeiro push:

1. `gh api -X PATCH repos/Gouchinha/<nome> -F allow_auto_merge=true`.
2. Um ruleset na `main` que exige o check `verificar` (o job da CI da base),
   sem «branches up to date»: `gh api repos/Gouchinha/claude-kit/rulesets`
   mostra o do claude-kit («main — CI verde antes de entrar»), que serve de
   modelo para o `POST repos/Gouchinha/<nome>/rulesets`.

Se alguma das chamadas for recusada (o acesso da sessão não chega às
definições), não se insiste: os dois passos vão para a lista dele, como
linha à mão (Settings → General → Allow auto-merge; Rules → Rulesets).

## 5. Acabar com a lista dele

`python3 ../../hooks/repo-novo.py lista <nome> --sitio servidor|nuvem --feito "<o que ficou feito>"…
[--servidor feito|lancado|dele] [--projeto feito|dele] [--n8n feito|dele|nao-se-aplica]`,
e num web ou serviço `--servico` (com `--testes --porta <produção>` se há
ambiente de testes). `--servidor`: `feito` se o `claudeup` correu aqui,
`lancado` se se lançou a sessão no servidor, `dele` se nenhuma das duas
(`--claudeup-feito` continua a valer como `feito`). Uma `--feito` por coisa
feita (repo criado, base escrita e primeiro push, ou PR da base, labels, `claudeup`
ou a sessão lançada, n8n, e o que foi saltado por já
existir). A saída é a lista numerada do
que é dele, com o comando exato, e é essa que se dá a ele, como está. Num web ou
serviço, depois do resto, vem a rede, por esta ordem: o DNS na Cloudflare, o túnel
ou direto (e o Access), o proxy host no NPM e, com ambiente de testes, os passos
do «Repo novo» do `previews/README.md` (DNS, AdGuard e NPM do `<nome>test`). A
Cloudflare e o NPM são só dele, nos dois sítios: o Claude não lhes mexe. Nada se
acrescenta de cabeça: se um passo ficou por fazer (labels sem script, a PR da
base por fundir), junta-se como linha à mão, depois da numeração do script.

## Resposta

Pelo guia `escrita.md` do plugin: até 10 linhas, fora as listas. 1.ª linha: o
resultado (`repo novo <nome> criado e com o primeiro push`, ou `… com a base
numa PR por fundir`). **Espera por ti**: a
lista numerada do passo 5, tal como saiu do script.
