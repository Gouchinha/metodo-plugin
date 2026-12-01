---
name: release
description: Pôr em produção — a versão sobe dentro da PR, o merge dele é o lançamento e a CI põe a tag; o Claude nunca cria tags nem commita versões na main. Usar quando ele pedir "põe em produção", "dá push na main", "faz merge" ou "sobe a versão", e para converter um repo ao modelo. Se o repo tiver uma skill local de produção (ex. /producao no asdecopos), essa tem prioridade.
---

# Pôr em produção

Push para `main` é produção: o deploy é automático. Por isso "põe em produção"
quer dizer deixar produção inteira pronta, por esta ordem e **sem perguntar**,
exceto onde está escrito que se pergunta.

## A regra única (o «modelo 1a»)

A versão é igual em todos os repos, e a regra é uma só:

- **A versão sobe DENTRO da PR.** O merge dele na `main` é o lançamento, e a
  CI põe a tag (o job `tag`, `X.Y.Z`, sem `v`) no commit que trouxe a versão.
- **O Claude nunca cria tags** nem faz commits de versão na `main`, nem
  integra na `main` por si: uma tag à mão podia ficar no commit errado, e uma
  tag publicada não se move.
- **O incremento não se pergunta: sai do tipo de mudança.** Quem o decide é o
  `versao.py` (ao lado do `escolhas.py`, no plugin), pelos commits da branch
  desde a `origin/main`:

  | os commits da PR têm | a versão |
  | --- | --- |
  | `!` antes dos `:` (`feat!:`), ou `BREAKING CHANGE` no corpo | maior (`X`) |
  | algum `feat` | do meio (`Y`) |
  | só `fix`, `chore`, `refactor`, `test`… (código sem `feat`) | o último número (`Z`) |
  | só `docs`, ou nada | não sobe (diz porquê) |

- **Quem sobe, e quando.**
  - **Fora de lote**: a sessão, como **último commit** antes da PR, por cima
    da `main` atualizada: `python3 <plugin>/versao.py subir` e o commit
    `chore: versão X.Y.Z` (a partir da pasta desta skill, `../../versao.py`).
    A verificação final corre depois dele (a subida muda a árvore).
  - **Num lote** (`/metodo:lancador`): nenhuma sessão toca na versão. O
    lançador sobe-a **uma vez**, ao juntar: depois dos merges e antes da
    verificação completa.
  - É idempotente: se a versão do HEAD já é maior do que a da `origin/main`,
    `subir` não faz nada e di-lo. Um conflito só na versão, quando a `main`
    subiu entretanto, resolve-se ficando com a versão da `main` e voltando a
    `subir`.

`versao.py atual`, `proxima` e `subir` (todos aceitam a pasta do repo e
`--base origin/main`) dizem a versão que lá está, a que os commits pedem e
escrevem-na — em `plugins/*/.claude-plugin/plugin.json` (claude-kit) ou no
`package.json` e `package-lock.json` (os outros repos), sem commit nem tag.

Depois do merge, só fica: **confirmar que o job `tag` ficou verde e que a tag
apareceu** (`git ls-remote --tags origin`), o estado do deploy, e o que testar
(passos 6 e 7, abaixo).

### No claude-kit: a versão nova chega à nuvem com a imagem

Só no claude-kit. As sessões de nuvem instalam o plugin a partir de `/opt/claude-kit`
(a cópia pública `Gouchinha/metodo-plugin`, que a CI atualiza a cada versão), mas o ambiente
`nuvem` guarda a imagem já preparada: uma versão nova só entra quando o setup script do ambiente
muda. Por isso, **depois do merge** de uma versão (e do job `publicar` verde):

1. O `versao.py subir` já acertou, na própria PR, a linha `# Versão do plugin nesta imagem: X.Y.Z`
   do `scripts/nuvem-setup.sh`. Confirmar que o `scripts/nuvem-setup.sh` da `main` a tem com a versão nova.
2. **Colar o `scripts/nuvem-setup.sh` inteiro no setup script do ambiente `nuvem`** com
   `update_environment` (`setup_script`, `script_change: "replaces the existing setup script"`; ver
   primeiro com `get_environment`). Pede a aprovação dele: é o que refaz a imagem. Diz-lho numa linha
   (`Preciso da tua aprovação para refazer a imagem da nuvem com a 0.42.0`).
3. Sem este passo, as sessões lançadas continuam a receber as skills e os scripts novos, porque o hook
   de arranque faz `git pull` da cópia em `/opt/claude-kit`, mas **não os hooks novos** (`hooks.json`),
   que só mudam com a imagem. Uma sessão a correr diz-o: «Plugin metodo atualizado para X.Y.Z nesta
   sessão: … os hooks novos só entram numa sessão nova».

Fora do claude-kit, ou numa sessão sem `update_environment`, deixar este passo nas «Espera por ti».

## Repo ainda não convertido: o fluxo antigo

Os managers ainda têm o fluxo antigo: `npm run release` depois do merge, e um
commit de versão na `main`. **Enquanto o workflow do repo não tiver o job
`tag`, vale o fluxo antigo**, como está abaixo, e a regra única acima não se
aplica: não se sobe versão na PR. Vê-se com
`grep -lE '^  tag:' .github/workflows/*.yml` (sem resultado, não está
convertido). O claude-kit já está convertido: os passos 1 a 5 não se aplicam
lá.

### Os passos do fluxo antigo

1. **Estado.** `git fetch --all` e `git pull --ff-only` (o hook de arranque
   já o fez, mas a sessão pode ter horas), e imediatamente antes de mexer:
   `git status --short` e `git rev-parse HEAD main origin/main`. Há outras
   sessões a trabalhar em paralelo.
2. **Integrar em `main`** — merge da branch de trabalho, fast-forward sempre
   que der.
3. **Versão — a única pergunta.** Dizer qual é a atual (`package.json`) e
   perguntar se sobe e para qual. Não assumir o incremento. (O `versao.py
   proxima` dá a sugestão que a regra nova daria.)
4. **`npm run release -- <patch|minor|major|X.Y.Z>`.** Nunca editar o
   `package.json` à mão. O script corre as verificações (aborta se falharem),
   atualiza `package.json`/`package-lock.json` e cria o commit
   `chore: versão X.Y.Z` **e a tag** — sem prefixo `v`, a mesma string que a
   app mostra.
   - **Nunca um commit de versão sem a tag.** É a tag que separa as versões nas
     novidades e que responde a "que código está em produção?".
   - Este commit é a única exceção à regra de não commitar na `main`: o
     `pre-commit` reconhece-o pela assinatura (só `package.json` e
     `package-lock.json`), porque o `npm version` chama o git sozinho.
5. **`git push origin main` e `git push origin --tags`.** A tag vai sempre.
6. **Confirmar** que o workflow passou (`gh run list`; na nuvem,
   `gh api repos/<dono>/<repo>/actions/runs`) e dizer o estado real,
   não o esperado. Nos managers, o workflow só publica a imagem no `ghcr.io`: o
   servidor puxa-a na próxima passagem do cron (`scripts/atualizar.sh`) — dizer
   isso, não "está em produção". O `AGENTS.md` (ou `CLAUDE.md`, num repo que ainda não converteu) do repo diz como se confirma o
   deploy nele.
7. **O que testar, como e onde.** Fechar com a lista "Depois do merge,
   testar" da PR (`/metodo:pr`), com os links de produção — é a primeira coisa
   que ele faz a seguir.

Num repo já convertido, só os passos 6 e 7 se aplicam, depois do merge dele.

## Converter um repo ao modelo

Fazer isto numa PR do repo, e a partir daí vale a regra única:

1. **O job `tag` no workflow** (o do claude-kit é o exemplo vivo,
   `.github/workflows/ci.yml` e `scripts/tag-versao.sh`): corre só em `push`
   para a `main`, depois do job de verificação (`needs`), com
   `permissions: contents: write`, um `concurrency` próprio (`group: tag`,
   `cancel-in-progress: false`) e `fetch-depth: 0`. Lê a versão do
   `package.json`, **cria a tag `X.Y.Z` (sem `v`) se ainda não existir** e
   faz push dela; se já existe, não faz nada (uma tag não se move). Num push
   que não mexeu na versão não tenta nada.
2. **Tirar o commit de versão na `main`**: o `npm run release` deixa de ser o
   caminho (apaga-se o script, ou fica só como `versao.py subir`), e a
   exceção do `pre-commit` para `chore: versão` deixa de ser precisa.
3. **Dizer no `AGENTS.md` (ou `CLAUDE.md`)** que a versão sobe na PR e que a
   CI põe a tag.

Um repo só passa a «convertido» quando o job `tag` está na `main` do
workflow: até lá, o fluxo antigo.

## Resposta

O que ele lê no fim, pelo guia `escrita.md` do plugin (que não se repete aqui): até 10 linhas, fora as listas que ele tem de percorrer.

- 1.ª linha: o resultado (`Versão 1.4.0 publicada, deploy ainda por confirmar`).
- **Espera por ti**: a lista «Depois do merge, testar», com os links de produção (é uma lista que ele percorre).
- **A seguir**: quando a versão nova chega ao ar, numa linha.

## CI e commits só de docs

Uma ideia do Tasker, uma spec ou o EM-CURSO (ficheiro) não compilam, não testam e não
publicam imagem (spec 006 do claude-kit). Ao criar ou mudar um workflow:

- **Classificar o commit dentro do job**, num passo que compara com a base
  (`pull_request.base.sha` numa PR, `github.event.before` num push), nunca
  com `paths`/`paths-ignore` no `on:`. Um workflow saltado não reporta, e uma
  ruleset que exija o check fica à espera dele para sempre.
- **A lista de ficheiros** sai de `git -c core.quotePath=false diff
  --no-renames --name-only "$base" HEAD`. Sem `--no-renames`, mover código
  para `docs/` passava por só docs. Sem `quotePath`, um nome com acentos
  contava como código.
- **Na dúvida há código**: base vazia, zeros, ou um commit que não existe →
  corre tudo. E só se salta com um `false` explícito.
- **Docs** são `docs/**` e `*.md`. No claude-kit só `docs/**`, porque as
  skills são markdown.
- **O lint corre sempre** quando também verifica markdown (`prettier
  --check .`).
- **Só docs → sem imagem nem deploy**: produção não reinicia por uma linha de
  markdown.
- **Nos workflows que publicam**, `cancel-in-progress` só em PRs. Mesmo assim,
  o GitHub guarda uma só run pendente por grupo e a mais nova cancela-a. Por
  isso, num push à `main` a base só conta se a run dela acabou em `success`
  (`gh api .../runs?head_sha=<base>`, com `actions: read`). Se não acabou,
  há código. Senão um commit de docs a seguir a um push de código cancelado
  deixava esse código fora de produção.

Exemplos vivos: o `deploy.yml` do `habitmanager` e o `ci.yml` do `asdecopos`.
