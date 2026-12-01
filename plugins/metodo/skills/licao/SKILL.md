---
name: licao
description: Registar um erro do Claude que ele corrigiu, para não se repetir noutra sessão — um guarda automático (teste, lint, hook, CI) quando der para o impedir à máquina, senão uma linha no AGENTS.md (ou CLAUDE.md) certo. Usar quando ele corrigir o Claude ("não é assim", "já te disse", "outra vez isto"), quando o Claude der conta de que errou numa coisa que se pode repetir, e no fecho, se houve correções na sessão.
---

# Registar uma lição

Cada sessão começa sem memória da anterior. Um erro que ele corrigiu hoje
volta amanhã, noutra sessão, a menos que fique escrito onde a sessão seguinte
o lê — ou, melhor, que deixe de ser possível.

## Só entra o que aconteceu

A fonte de uma lição é **um erro observado**: a tarefa, o que o Claude fez, a
correção dele (ou a prova de que estava errado). Não se escrevem lições
preventivas, "para o caso de", nem regras genéricas que qualquer modelo já
sabe. Um deslize que não se repete (uma gralha, um ficheiro errado aberto)
não é lição.

Uma correção dele já é uma decisão — não é preciso perguntar se se regista.
Pergunta-se só onde houver escolha a fazer (abaixo).

## 1. Já há regra?

Procurar no `AGENTS.md` (ou `CLAUDE.md`, num repo que ainda não converteu) do repo, no `~/repos/CLAUDE.md` e nas skills do
`metodo` uma linha que já cubra o caso.

- **Há, e não foi seguida** — não se duplica. Ou a linha está escondida ou
  vaga (torná-la concreta, com o caso), ou é uma regra que não chega escrita
  e tem de passar a guarda (passo 2).
- **Não há** — segue.

## 2. Dá para impedir à máquina?

Uma regra escrita depende de alguém a ler; um guarda não. Se o erro se
consegue apanhar automaticamente, **propõe-se o guarda em vez da linha**:

- um teste (como o `cobertura.spec.ts` apanha uma action sem MCP);
- uma regra de lint ou do `svelte-check`;
- o `pre-commit` ou o hook `Stop` do repo;
- um passo no CI.

Mexer num guarda é decisão dele: mostra-se o que apanharia e o custo, em
escolha múltipla (guarda / só a linha / nada). O guarda aprovado entra pelo
`/metodo:us` (teste primeiro, também aqui) e fica listado na secção "Guardas
automáticos" do `AGENTS.md` (ou `CLAUDE.md`, num repo que ainda não converteu) do repo.

## 3. Senão, uma linha — no sítio certo

- **Só deste repo, e vale para qualquer agente** → o `AGENTS.md` (ou `CLAUDE.md`, num repo que ainda não converteu), na secção que
  encaixa (regras de código, regras permanentes, "O que NÃO fazer", antes de
  codares).
- **Só deste repo, e só do Claude Code** (skills `/metodo:*`, hooks, ferramentas
  do Claude) → o `CLAUDE.md` do repo, na secção própria do Claude.
- **Comum aos repos, numa regra curta** → `~/repos/CLAUDE.md`.
- **Comum, num procedimento** → a skill do `metodo` que trata disso: entra no
  uma issue `ideia` no claude-kit (ou, enquanto ele tiver `docs/EM-CURSO.md`,
  uma linha do `docs/ideias.md`, no formato da secção «Formato do
  `docs/ideias.md`» do `/metodo:ideia`), e a skill muda-se numa sessão lá.

Não vai para a memória automática do Claude: essa fica nesta máquina e nesta
pasta, não chega aos worktrees nem a outras sessões noutro sítio. O
`AGENTS.md` e o `CLAUDE.md` vão com o repo.

Como se escreve:

- **O que fazer, concreto** — o comando exato quando o erro foi um comando
  ("`npm run ci`, não `npm test`"), o ficheiro ou a função pelo nome.
- **Porquê, numa frase** — o que correu mal. Sem o porquê, a regra parece
  arbitrária e é a primeira a ser contornada.
- **A data do caso**, como as outras decisões dele ("Decisão dele,
  2026-09-18").

Uma linha, não um parágrafo. Se precisa de um parágrafo, provavelmente é
procedimento e pertence a uma skill.

## Resposta

O que ele lê no fim, pelo guia `escrita.md` do plugin (que não se repete aqui): até 10 linhas, fora as listas que ele tem de percorrer.

- 1.ª linha: o resultado (`Lição registada no AGENTS.md de <repo>`, ou no `CLAUDE.md` num repo por converter).
- **Espera por ti**: confirmar a linha tal como ficou, que é ele que sabe se a lição é a certa.
- **A seguir**: a PR, se a lição foi para outro repo; senão nada.

## 4. Registar

Depende de onde a linha foi parar:

- **`AGENTS.md` (ou `CLAUDE.md`) do repo** — commit próprio, `docs:`, na branch de trabalho
  da sessão (ou numa branch nova a partir da `origin/main`, se não houver),
  e segue com o resto do trabalho até à PR.
- **`~/repos/CLAUDE.md`** — não está em nenhum repo git: edita-se no sítio e
  diz-se a ele que essa mudança não tem histórico.
- **A ideia no claude-kit** — é outro repo. Issue `ideia` (`issue_write` em
  `Gouchinha/claude-kit`, sem branch nem PR); enquanto ele tiver o
  `docs/ideias.md`, branch nova a partir da `origin/main` dele (`git -C
  ~/repos/claude-kit`), commit e PR. É a única
  vez em que se mexe noutro repo a partir daqui, porque deixar para depois é
  perder a lição.

Na resposta, mostrar-lhe a linha tal como ficou — é ele que sabe se a lição
tirada é a certa.
