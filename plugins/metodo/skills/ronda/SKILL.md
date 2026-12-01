---
name: ronda
description: A ronda nativa — uma tarefa agendada do Claude Code por repo que, de segunda a sexta às 02:17 de Lisboa, abre uma sessão de nuvem nova e implementa UMA feature inteira (uma spec autorizada com `**Ronda:** sim.`), US a US, numa PR em draft para ele rever de manhã. Montar, ver, pausar e apagar a tarefa de um repo, e o prompt que ela leva. Usar quando ele pedir a ronda, a ronda noturna, para pôr um repo na ronda, ou chamar /metodo:ronda.
---

# Ronda nativa

> **Outro agente:** sem as ferramentas `mcp__claude-code-remote__*`, não crias a tarefa: dá-lhe o prompt do passo 2 e os campos do passo 1 para a criar à mão em claude.ai/code/routines.

Substitui o relógio do servidor (`ronda/`, o systemd e o `claude -p`, spec 028):
em vez de uma US por noite no servidor, uma **tarefa agendada** do Claude Code
abre uma sessão de nuvem nova a uma hora fixa e implementa a **feature inteira**
(todas as US da spec), numa só PR em draft. A tarefa guarda um prompt, o
repositório e o ambiente; cada disparo começa do zero, por isso o prompt tem de
se bastar a si próprio. **Nunca as duas no mesmo repo**: um repo está no relógio
do servidor (`ronda/config.json`) ou aqui.

A autorização de uma spec é a de sempre (spec 028, US1): a linha
`**Ronda:** sim.` logo a seguir à linha `**Depende de:**`, posta pelo
`/metodo:ideia` e nunca por esta skill. Sem a linha, ou com `não`, a ronda não
lhe toca; tirar a autorização é mudar a linha na `main`. A escolha `ronda`
(skill `escolhas`: `perguntar` | `nao` | `sim`) decide só o que o
`/metodo:ideia` escreve nessa linha sem perguntar a cada spec; o
`/metodo:lancador` pergunta-a uma vez em cada lançamento (não fica guardada no
global); esta skill não a lê, e uma spec já escrita não muda com ela.

## 1. Montar a tarefa de um repo

Uma tarefa **por repo**. Não há ronda «de todos os repos».

**Pela ferramenta**, a partir de uma sessão **desse** repo:

1. `mcp__claude-code-remote__list_environments`: o ambiente chamado `nuvem` (o
   único de nuvem; os `gouchinha-server:…` são do servidor, não servem aqui).
2. `mcp__claude-code-remote__create_trigger` com:
   - `name`: `Ronda <repo>`;
   - `prompt`: o bloco do passo 2, com `<repo>` trocado pelo nome do repo
     (`Gouchinha/<repo>`);
   - `create_new_session_on_fire: true` (uma sessão nova em cada disparo);
   - `cron_expression`: `CRON_TZ=Europe/Lisbon 17 2 * * 1-5` (segunda a sexta,
     02:17 de Lisboa; a hora é a que ele pediu, não se «jittera»);
   - `environment_id`: o do `nuvem`;
   - `notifications: {"push": true}` (avisa-o no telemóvel quando acaba);
   - `initiation: "human_request"`.
3. **Confirmar com um disparo** (`fire_trigger`, com a tarefa recém-criada) que
   a sessão arranca **no repo certo** (o nome da sessão e a pasta de trabalho).
   Não está documentado de onde uma tarefa criada pela ferramenta tira o
   repositório: a ferramenta não tem esse campo (a interface tem). O prompt
   leva um passo que junta o repo à sessão se ela não arrancar nele (passo 2),
   mas não se dá a tarefa por boa sem ver a sessão a arrancar. Se não arrancar
   no repo certo, **apagar a tarefa** (`delete_trigger`) e criá-la pela
   interface. O disparo de teste implementa mesmo uma feature, se houver
   candidata: dizê-lo a ele antes, ou pôr o prompt de teste a pedir só
   «diz em que repo estás e acaba» e trocar pelo verdadeiro com
   `update_trigger` depois de confirmar.

**À mão**, em claude.ai/code/routines: um agendamento novo com o prompt do
passo 2, o **repositório** `Gouchinha/<repo>`, o ambiente `nuvem`, a repetição
«dias úteis às 02:17» (fuso de Lisboa) e a notificação no fim.

**Ver, pausar, apagar** (tudo por `mcp__claude-code-remote__`):

- ver: `list_triggers` (o `next_run_at`, o `last_run` e o `enabled` de cada
  uma), ou `get_trigger` com o id;
- pausar: `update_trigger` com `enabled: false` (volta com `true`); uma noite
  só: pausar e voltar a ligar de manhã;
- mudar o prompt ou a hora: `update_trigger` com `prompt` ou `cron_expression`;
- apagar: `delete_trigger`. Apaga também as sessões que a tarefa já abriu.

## 2. O prompt da tarefa

Um bloco para copiar, tal como está (`<repo>` é o único campo a trocar):

````text
É de noite, ninguém está a ver. Trabalhas no repo Gouchinha/<repo> (a pasta chama-se <repo>). Se a pasta onde arrancaste não é um clone dele, junta-o com mcp__claude-code-remote__add_repo (owner Gouchinha, repo <repo>, access push), clona-o como a ferramenta indicar e trabalha lá; se não conseguires, acaba e diz numa linha que a ronda não teve o repo.

Esta é a ronda noturna: implementar UMA feature inteira (uma spec), US a US, numa só PR em DRAFT para ele rever de manhã. Cada disparo começa do zero: não contas com nada de ontem. Fala com o GitHub só por `gh api` (REST) ou pelo MCP do GitHub; `gh pr`, `gh issue` e `gh project` não funcionam aqui.

1. Escolher a spec (sem implementar nada ainda). `git fetch origin` e lê tudo da origin/main.
   - Uma PR da ronda aberta neste repo: lista as PRs abertas (`gh api "repos/Gouchinha/<repo>/pulls?state=open&per_page=100"`). Se alguma tem a branch a começar por `ronda/` ou `auto/`, acaba já, sem fazer nada, com uma linha: «Ronda: já há a PR #N da ronda por rever.» As features não se empilham sem revisão.
   - Candidatas: as specs de docs/features/ cuja linha `**Depende de:**` existe e é seguida da linha `**Ronda:** sim.` (sem ponto, ou com ele). Sem a linha, ou com `não`: não lhes tocas. Só entram as que ainda têm US por implementar: a issue `spec` aberta (`gh api "repos/Gouchinha/<repo>/issues?labels=spec&state=open&per_page=100"`; as US são as sub-issues `us` abertas dela), ou, num repo que ainda tem docs/EM-CURSO.md, a spec que está na secção «Specs por implementar» com `faltam US…`.
   - Dependências satisfeitas: cada uma do «Depende de» tem de ser um número de spec deste repo, já fundida (a issue `spec` dela fechada, ou fora do «Specs por implementar»; o ficheiro na origin/main; nenhuma PR aberta que a cite). Uma dependência de outro repo («taskmanager 030») ou escrita em texto que não é um número fica por satisfazer: salta a spec. `nenhuma` está satisfeita.
   - Reservas: salta a spec com a label `em-curso` (outra sessão está nela), ou com branch remota ou PR aberta que a cite.
   - Escolhe a primeira que sobrar, pela ordem do número. Se não sobrar nenhuma, acaba sem fazer nada com uma linha: «Ronda: nada para implementar (<o motivo: nenhuma autorizada, dependências por satisfazer, reservadas…>).»
   - Reserva-a: põe-lhe a label `em-curso` (`gh api -X POST repos/Gouchinha/<repo>/issues/<N>/labels -f "labels[]=em-curso"`).

2. Implementar a feature inteira. Branch nova a partir da origin/main: `ronda/<NNN>-<nome-da-spec>`. Lê a spec e segue o método de /metodo:us (se a skill não existir, lê plugins/metodo/skills/us/SKILL.md e aplica-o): para cada US, pela ordem, o teste primeiro (que falha pelo motivo certo), depois o código, e UM commit por US com o trailer Changelog. Uma US só está pronta quando os Acceptance Criteria dela estão conferidos um a um. Só se implementa o que está na spec.

3. Antes do push, tudo verde. Junta a origin/main (`git fetch origin && git merge origin/main`) e resolve o que houver. Corre a verificação COMPLETA do repo, a mesma que a CI corre (o comando do `Verificar:` do AGENTS.md ou CLAUDE.md; se não o houver, o que está em .github/workflows/). Só avanças com ela verde; se não a consegues pôr verde, vai para o ponto 6.

4. A versão sobe no último commit (regra 1a: a versão sobe dentro da PR e o merge, que é dele, é o lançamento; a CI põe a tag): `python3 <plugin>/versao.py subir`, onde <plugin> é a pasta do plugin metodo (acha-a com `find ~/.claude/plugins -name versao.py -path "*metodo*"`; no claude-kit é plugins/metodo/). Um commit só para isso. Se não achares o script, não inventes a versão: diz na descrição da PR que falta subir a versão.

5. Um só push, da tua branch: `git push -u origin ronda/<NNN>-<nome>`. Abre UMA PR em DRAFT (`gh api repos/Gouchinha/<repo>/pulls -f title=… -f head=ronda/<NNN>-<nome> -f base=main -F draft=true -f body=…`). A descrição segue /metodo:pr (plugins/metodo/skills/pr/SKILL.md) e começa, na primeira linha, por «🌙 Ronda noturna de <AAAA-MM-DD> — rever antes de sair de draft.», com o resultado da verificação, o que mudou e o que ele deve testar. Leva `Closes #<issue>` de cada US e da spec (as issues fecham no merge dele; sem issues, sem `Closes`). Se o repo tem previews (previews.json com `tipo` que não é `nenhum` nem `workers`), põe a label `preview` na PR (`gh api -X POST repos/Gouchinha/<repo>/issues/<PR>/labels -f "labels[]=preview"`), para ele a ver no telemóvel. O merge é dele: NUNCA ligues o merge automático, nem marques a PR como pronta. Acaba com uma linha: o link da PR e o que fizeste.

6. Se ficares bloqueada (a verificação não passa, uma US precisa de uma decisão, falta uma migração, o tempo acaba): deixa o que fizeste em commits, faz o push e abre a PR em DRAFT na mesma, com a descrição a dizer o que está feito, o que falta e porquê (e a falha da verificação, se foi ela). Se não tens nada para mostrar, não abras PR: tira a label `em-curso` da spec e acaba a dizer porquê.

Nunca: push para a main ou para outra branch que não seja a tua; merge (nem automático); deploy ou release; mexer em tags; correr migrações num ambiente de produção nem criar ficheiros de migração da base de dados (se uma US precisa de uma migração, para nessa US e diz na PR que falta e porquê); `--no-verify` nem desligar um teste para passar; tocar em docs/EM-CURSO.md ou docs/ideias.md.
````

## 3. O que se salta, e porquê

Do seletor do relógio (`ronda/selecionar.py`) mantém-se tudo o que protege o
que ele não autorizou, adaptado ao GitHub por REST:

- **Sem `**Ronda:** sim.`** (ou sem «Depende de»): ele não a autorizou.
- **Dependências por satisfazer** (spec 034): a feature assentaria em código
  que ainda não está na `main`; as de outro repo ou em texto livre não se
  veem daqui, por isso contam como por satisfazer.
- **Reservada** (`em-curso`, branch ou PR que a cite): outra sessão ou ele
  estão nela.
- **Já há uma PR da ronda aberta**: no relógio o teto eram 2 PRs de US; agora
  é **uma** feature por vez, e a seguinte espera pela revisão da anterior.

As proibições são as da spec 028 (nunca merge, push para a `main`, deploy,
migrações, tags), com uma troca: a subida da versão, que o relógio proibia, é
agora o último commit da PR (modelo 1a). O que muda de sítio: o limite de
tempo é o da sessão de nuvem (já não há `limite_minutos`), o registo é o das
sessões e das PRs (já não há `~/.local/state/ronda/`), e o interruptor é pausar
a tarefa (passo 1).

## Resposta

Pelo guia `escrita.md` do plugin: até 10 linhas, fora as listas. 1.ª linha: o
resultado (`ronda do <repo> montada: dias úteis às 02:17`, ou `tarefa pausada`).
**Espera por ti**: o que só ele faz (autorizar uma spec com `**Ronda:** sim.`,
ou a criação pela interface se o disparo de teste não arrancou no repo certo).
**A seguir**: o próximo disparo, numa linha.
