---
name: em-curso
description: Regras do quadro de pendentes que atravessa sessões — issues com label de vez, ou o docs/EM-CURSO.md num repo ainda não migrado. Usar ao abrir ou fechar uma sessão de trabalho, ao acabar algo que lá esteja, e quando surgir uma decisão pendente dele, trabalho adiado ou trabalho a meio — que nas issues nascem sozinhos (uma issue por passo) e nos ficheiros só entram com o sim dele, no fim do fecho.
---

# O quadro de pendentes

## Regime das issues (spec 040)

Num repo **sem** `docs/EM-CURSO.md` nem `docs/ideias.md` nem `docs/ideias.md` (guia `issues.md` do plugin) o quadro são
as issues abertas. As regras são as de sempre, noutro suporte:

- **Nasce sozinho, sem pergunta** (spec 045): o que sobra entra logo que a
  sessão sabe que não o vai resolver, e o mais tardar na entrega (fecho, PR
  aberta, resumo ao lançador). Que label e que formato (uma issue por passo):
  guia `issues.md`, «Quando nasce um pendente». Antes de criar, procura-se uma
  issue aberta que já cubra o mesmo.
- **De quem é a vez** é a label: `vez:tua` (decisão ou ação dele),
  `vez:minha` (espera por uma sessão), `vez:servidor` (passo de consola no
  servidor), `vez:terreno` (por confirmar no terreno), `vez:app` (à espera da
  app). Passar a vez é trocar a label; um comentário dele passa-a ao Claude
  (workflow `pendentes`), e fechar dá por feito.
- **O que fica feito, sai**: a PR que o conclui leva `Closes #N` e a issue
  fecha no merge. Feito em parte: a issue fica, com o corpo reescrito para
  dizer só o que falta. Não se apagam issues.
- **Cada pendente liga ao contexto**: o corpo liga ao commit, à PR, à spec ou
  ao chat.
- **Specs por implementar** = issues `spec` abertas; as US que faltam são as
  sub-issues `us` abertas. A PR de cada US leva `Closes #<sub-issue>` e a da
  última leva também `Closes #<spec>`.
- **Os «Depois do merge, testar»** ficam na descrição da PR; no merge, o
  workflow `pendentes` cria uma issue `vez:terreno` por ponto.
- **Reservas**: `em-curso` marca o que uma sessão lançada tem em mãos
  (`/metodo:lancador`).

O resto desta skill descreve o regime dos ficheiros, para os repos que ainda
têm o `docs/EM-CURSO.md`.

## Regime dos ficheiros: `docs/EM-CURSO.md`

Responde a uma pergunta só: **o que está começado e por acabar?** Não é diário
de bordo nem registo do que se fez.

Teste antes de escrever, ou de deixar ficar, uma entrada: _isto é uma coisa
que alguém tem de fazer a seguir?_ Se não, não pertence aqui.

## O que fica feito, sai

Quando uma coisa fica feita, **a entrada é apagada na mesma sessão** — não se
marca "✅", não se risca, não se move para uma secção de histórico.

- O histórico já existe em dois sítios melhores: o `git log` e as novidades
  geradas a partir dele. Uma terceira cópia à mão só serve para divergir.
- Já mordeu: um EM-CURSO chegou a 426 linhas, 18 dos 25 pontos eram trabalho
  feito, e um deles mandava aplicar migrations aplicadas há dias.
- Feito **em parte**: a entrada fica, reescrita para dizer só o que falta.

## Specs por implementar

Uma spec escrita e por implementar é trabalho que alguém tem de fazer a
seguir — por isso tem lugar aqui, numa secção própria, **"Specs por
implementar"**, a seguir à do Claude. Uma linha por spec, com as User Stories
que faltam e o total:

```
- **007 — Specs por implementar no EM-CURSO**
  ([spec](features/007-specs-por-implementar.md)) — faltam US1, US2, US3
  (de 3).
```

- **Entra** no commit `docs:` que escreve a spec (`/metodo:ideia`). Se uma
  spec existente ganha User Stories, a linha passa a contá-las.
- **Encolhe** no commit de cada User Story (`/metodo:us`): a US sai da
  linha. Uma US que leva várias PRs só sai na que a dá por feita.
- **Sai** no commit da última US que faltava.
- A secção vazia fica com "Nada pendente.", como as outras.
- A linha só diz o que falta; o resto (decisões, critérios) vive na spec.

## O que não vai para aqui (e onde vai)

| Tipo de nota                       | Onde vive                                        |
| ---------------------------------- | ------------------------------------------------ |
| O que foi implementado             | `git log` / novidades                            |
| Decisões de desenho de uma feature | "Decisões tomadas" na spec da feature            |
| O conteúdo de uma spec             | a spec — aqui só as User Stories que faltam      |
| Consequências a rever com uso real | "Ideias para complementar" da feature            |
| Ideias por trabalhar               | `docs/ideias.md`                                 |
| Procedimentos e notas de teste     | `docs/setup.md`                                  |
| Bugs corrigidos                    | o commit `fix:` que os corrigiu                  |
| Lições de como trabalhar           | `AGENTS.md` do repo (ou `CLAUDE.md`), ou guarda (`/metodo:licao`) |

## O que entra: só com o sim dele, no fecho (regime dos ficheiros)

Decisão dele, 2026-11-15 (spec 021). Durante a sessão, **nada novo entra no
quadro**. O que sobra fica na conversa (e, se for um teste, na descrição da
PR) até à pergunta do fim do `/metodo:fecho`, onde ele marca o que entra.
Sem resposta, não entra nada; o que ele não marca desaparece.

O que sobra, e que só entra por essa pergunta:

- **Testes no terreno** — os «Depois do merge, testar» das PRs (`/metodo:pr`).
  Vivem na descrição da PR, não em «Por confirmar no terreno», nem ao abrir
  a PR nem quando ele faz merge.
- **Decisão pendente dele** — uma pergunta que só ele responde e que ele não
  responde já, ou adia ("penso nisso depois", "envio quando tiver"): o que
  está em causa e, se for o caso, a nota para não voltar a perguntar até
  haver novidade.
- **Trabalho planeado, não começado** — ele concorda com um plano para depois
  ("fica para a próxima sessão"): com detalhe suficiente para retomar sem
  reconstruir esta conversa.
- **Trabalho a meio** — uma tarefa dividida em partes: o que falta.

Continua sem pergunta, porque não é sobra:

- a linha em **"Specs por implementar"** (acima);
- **apagar** o que ficou feito, e a entrada de uma decisão que ele já tomou (se tem
  consequências para o código, fica em "Decisões tomadas" na spec);
- **reescrever** uma entrada que já lá está para dizer só o que falta;
- o destino que ele escolheu numa triagem (`/metodo:ideia`, «adiada») ou numa
  retrospetiva (`/metodo:retrospetiva`), ou a passagem para sessão nova que
  ele escolheu no aviso de gastos: aí ele já disse que sim.

## Como escrever

Uma feature citada pelo número leva também o nome e a sessão que a tem
(`015 — versão do plugin no arranque (SKILL 2)`): regra «Números no chat»
do hook de arranque, specs 016 e 052.

- Agrupado por **de quem é a vez** — decisão dele, ação fora do Claude Code,
  configuração de produção, specs por implementar, por confirmar no terreno
  — e não por data.
- Explícito sobre quem decide: "à espera dele" não é o mesmo que "à espera de
  credenciais" nem que "por implementar".
- Cada pendente liga ao commit, PR, ficheiro ou spec que lhe dá contexto.

## Manutenção

- **Ao abrir uma sessão**: ler o ficheiro e apagar o que entretanto ficou
  feito, antes de acrescentar seja o que for.
- **Ao acabar trabalho**: apagar a entrada no mesmo commit que o conclui, não
  num commit de arrumação à parte.

Isto não substitui a lista de tarefas da sessão (essa é o passo-a-passo dentro
de uma conversa). O EM-CURSO é o que atravessa sessões e teria de ser
reconstruído do zero sem ele.
