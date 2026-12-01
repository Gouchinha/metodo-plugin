---
name: correr
description: O que é comum a correr, ver e validar qualquer manager em dev — Node 22, o mapa de portas, preview do build, captura e mobile-first. Usar sempre que for preciso arrancar, testar ou fotografar a app; o que é específico (porta, .env, login) está na skill `run` do repo.
---

# Correr um manager em dev

Esta skill é a parte comum. A porta, o `.env`, o login e os avisos próprios do
repo estão na skill `run` dele — ler as duas.

## Node 22, sempre

O `node` por omissão é a v18 e nela o `vite` e o `vitest` nem arrancam. O
`nvm use` sozinho falha nalguns shells (`$NVM_DIR` não vem definido):

```bash
export NVM_DIR="$HOME/.nvm" && \. "$NVM_DIR/nvm.sh" && nvm use && npm run dev
```

Se disser que a v22 não está instalada, `nvm install` uma vez.

## Mapa de portas (dev e preview, todas `strictPort`)

| Porta     | Repo              |
| --------- | ----------------- |
| 4000      | `moneymanager`    |
| 4011      | `habitmanager`    |
| 4013      | `playlistmanager` |
| 4014      | `gymmanager`      |
| 4030/4031 | `bookmanager`     |
| 4100      | router dos previews das PRs (todos) |
| 4101–4199 | previews das PRs, dados pelo `preview.py` |
| 4200–4299 | worktrees, dadas pelo `scripts/worktree.sh` |

O 4001 é de outro utilizador. Porta ocupada dá erro em vez de saltar para
outra: libertá-la, nunca mudar de porta nem usar a de outro repo. A 4100–4199
não se usa à mão: é do `previews/preview.py` do claude-kit.

**Num worktree, a porta é a do `.env` dele, não a fixa do repo.** O
`scripts/worktree.sh <repo> <branch>` do claude-kit cria o worktree (branch
nova a partir da `origin/main`), reserva-lhe uma porta da 4200–4299 e põe-na no
`.env` dele (`PORT` e `ORIGIN`); dois worktrees do mesmo repo arrancam o dev ao
mesmo tempo sem chocar. Ler a porta do `.env` (`grep ^PORT= .env`) antes de
arrancar, e nunca usar a fixa do repo num worktree. Remove-se com
`scripts/worktree.sh --remover <caminho>`, que liberta a porta. A produção é a
3010–3015 (`127.0.0.1`).

## Preview do que vai para produção

Há dois, e não se confundem:

- **O da PR, para ele** — `https://pr-<N>.<app>test.gouchinha.me`. Arranca
  sozinho quando a PR abre e a cada push (spec 012), numa porta da 4101–4199,
  com uma cópia da base de dados de dev só dessa PR e as integrações de saída
  desligadas. Não se arranca à mão; para o refazer:
  `python3 ~/repos/claude-kit/previews/preview.py arrancar <repo> <N>`. O
  estado e o log estão em `~/.local/state/previews/registo.json` e
  `~/previews/<repo>-pr<N>.log`.
- **O local, só para mim** — o de baixo, na 4177, para capturas e `curl`
  antes de haver PR.

O `npm run dev` não apanha o que só rebenta no build. Para correr o que o
container corre, numa porta livre (4177 salvo indicação do repo):

```bash
npm run build
set -a; . ./.env; set +a
nohup env PORT=4177 ORIGIN=http://127.0.0.1:4177 node build > /tmp/<repo>.log 2>&1 &
```

- **`ORIGIN` faz falta**: sem ele o `adapter-node` recusa qualquer `POST` de
  formulário com 403 e o login nunca passa.
- **Reconstruir obriga a reiniciar**: os chunks do `build/` mudam de nome e o
  processo antigo fica a servir 500.
- O `curl` de login depende do repo (nome do campo e da action): está na
  skill `run` dele.

## Ver as páginas sem depender do utilizador

`npm run captura` grava PNGs em `.capturas/` e eu consigo abri-los — usar isto
para validar aspeto e geometria em vez de inspecionar o SVG ou o CSS à mão.
Contra um build já a correr: `BASE_URL=http://127.0.0.1:4177 npm run captura`
(no gymmanager a variável chama-se `BASE`, e o script não arranca o dev
sozinho). A skill `run` do repo diz que páginas e tamanhos cobre.

## Ao validar

- Mobile-first: ver primeiro a ~375px (o gymmanager a 420px); desktop depois.
- Dar o trabalho por terminado só com `npm run ci` verde (lint, check, test,
  build, pela ordem do CI).
