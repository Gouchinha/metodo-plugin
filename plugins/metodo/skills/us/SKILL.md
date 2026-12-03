---
name: us
description: Implementar uma User Story já especificada, ou corrigir um bug — testes primeiro e que valham, um commit por US com trailer Changelog, e só dar por feito o que se verificou. Usar ao começar código de uma feature ou de um fix, ao escrever testes, ao escrever os commits, e antes de dizer que algo está feito ou corrigido.
---

# Implementar uma User Story (ou corrigir um bug)

> **Outro agente:** sem os hooks do plugin (estado da sessão, guarda do push), segue à mão o que aqui está: a verificação do `Verificar:` do `AGENTS.md` verde antes do push, e um só push por US.

## Quem escreve o código

Spec 026. A implementação sai sempre pelo Sonnet, seja qual for o modelo
desta sessão (o que o system prompt diz ou o `/model` mostra).

- **Sessão em Sonnet**: escreve o código e os testes no fio principal, como
  em tudo o resto desta skill.
- **Sessão noutro modelo** (Opus, Fable, Haiku): o código e os testes saem
  por **um sub-agente `Agent` com `model: "sonnet"`**, uma chamada por User
  Story (ou por fix). O prompt leva o que ele precisa para trabalhar sozinho:
  - a spec e a US (caminho e número) e a branch;
  - as regras desta skill: teste que falha primeiro e pelo motivo certo, um
    commit por US com o trailer `Changelog:`, a US a sair do
    `docs/EM-CURSO.md` no mesmo commit, correr
    `estado-da-sessao.py --us <n>/<total>` no início, e nada de push;
  - o comando de verificação do repo (o do `CLAUDE.md`, pela
    `hooks/fila.sh`).
- **O fio principal continua a decidir.** Lê o resultado, vê o diff e corre
  os testes (o relatório do sub-agente diz o que ele acha que fez), e
  responde-lhe se falta alguma coisa.
- **Perguntas a meio voltam ao fio principal**: o código diverge de
  `docs/`, uma decisão que a spec não cobre. O sub-agente para e devolve a
  pergunta; o fio principal pergunta a ele. O sub-agente não decide em nome
  dele.

A guarda `hooks/so-sonnet-implementa.py` nega edições a código e testes
feitas fora do Sonnet: esquecer esta secção dá uma chamada negada, não
código escrito noutro modelo.

## Antes do código

- **Primeiro, pull.** O hook de arranque já o faz ao abrir a sessão, mas a
  sessão pode ter horas e há outras a fazer merge em paralelo: `git fetch` e
  `git pull --ff-only` antes de abrir a branch. Branch nova sai sempre da
  `origin/main` atualizada; se a desta sessão já foi mergeada, o trabalho novo
  vai numa branch nova, não em cima da antiga.
- **Numa sessão de nuvem, o nome da branch antes do primeiro commit** (spec
  049): a app dá um nome ao acaso (`claude/<…>`) ou nenhum (HEAD solto). Na
  raiz do repo (é lá que o git corre), `python3 <plugin>/branch.py renomear --tipo
  <feat|fix|docs|chore|refactor|test> --resumo "<o assunto, curto>"`, com
  `<plugin>` a pasta dois níveis acima desta skill, troca-o
  por `<prefixo>/<tipo>/<resumo>`, mantendo o prefixo da app. Não mexe numa
  branch que já tem nome com sentido nem numa já empurrada (diz porquê); se
  mudou, diz-se a ele numa linha. Uma sessão lançada com a branch no prompt
  usa essa. No servidor não se corre (o `worktree.sh` dá o nome).
- Só se implementa o que está em `docs/features/`. Não se inventam features.
- Uma feature de cada vez, branch própria, PR pequeno. Se o `AGENTS.md` (ou `CLAUDE.md`, num repo que ainda não converteu) do
  repo tiver um comando para abrir a branch (ex.: `npm run feature`), usa-se
  esse.
- Se o código real divergir do que está em `docs/`, parar e perguntar qual das
  versões vale. Nunca atualizar a doc em silêncio para bater com o código, nem
  o contrário.
- **No início de cada User Story**, correr `python3 <plugin>/hooks/estado-da-sessao.py
  --us <n>/<total>` (a partir da pasta desta skill: `../../hooks/estado-da-sessao.py`),
  com o número da US e o total da spec — põe o estado no nome da sessão.

## Testes antes da implementação

Decisão dele, 2026-09-18.

- Numa User Story, o teste que descreve o comportamento escreve-se primeiro
  e **vê-se a falhar**. Só depois o código.
- Num bug, primeiro a causa (`/metodo:depurar`), depois o teste que o
  reproduz.
- **A falhar pelo motivo certo**: na asserção, com a mensagem que se
  esperava — não por um import partido ou uma gralha.
- **Se passa logo à primeira**, uma de duas: o teste não testa o que se
  pensava (corrige-se o teste), ou o comportamento já existe. No segundo
  caso o código e `docs/` não batem certo — para-se e pergunta-se qual vale,
  como acima; não se força o teste a ficar vermelho.
- Depois, o código mínimo que o põe verde. Nada de opções e
  parâmetros que nenhum teste pediu.
- Exceção só onde o teste automático não chega — scripts do servidor,
  serviços externos reais (Nextcloud, HTML de sites de terceiros). Aí a PR diz
  porque não há teste e como se verificou à mão.

## Um teste que vale

Um teste existe para apanhar uma avaria concreta. Antes de o escrever:
**que mudança no código o faria falhar?** Se não há resposta, o teste não
protege nada.

- **O valor esperado escreve-se à mão** — um literal, um caso conferido. Se
  é calculado com o próprio código que se testa (ou com os helpers dele),
  passa sempre, faça o código o que fizer.
- **Testa-se o comportamento, não o mock.** Uma asserção que só confirma que
  o mock foi chamado, ou que o elemento do mock aparece, não diz nada sobre a
  app. Faz-se mock só do lento ou externo (Nextcloud, Firefly III, YouTube,
  rede) e o resto fica real; e a resposta falsa tem a forma **completa** da
  real, não só os campos que o teste lê.
- **Código de produção não ganha métodos só para os testes.** Limpezas e
  atalhos de teste vivem nos utilitários de teste.
- **Nem framework nem constantes.** Testar que o SvelteKit chama a action, ou
  que `MAX` vale 5, só falha quando alguém decide mudar — e dorme nos bugs.
  Testa-se o comportamento que depende disso.
- **No fim, mutar de cabeça**: uma constante errada, o ramo trocado, um
  retorno vazio, a validação de vazio/zero/sem permissão em falta. Para cada
  uma, algum teste devia ficar vermelho. A que nenhum apanha é comportamento
  desprotegido.

## Commits

**Um commit por User Story ou por fix**, não um commit com tudo. As novidades
da app são geradas a partir do assunto de cada commit `feat:`/`fix:`; um commit
que junta sete coisas produz uma linha inútil.

**Trailer `Changelog:`** — a frase que ele vai ler nas novidades, escrita do
ponto de vista de quem usa a app:

```
feat: 002 US17 — ponto de encontro do evento, com exceção por pessoa

Changelog: Passa a haver ponto de encontro no evento — e podes definir um
diferente para cada pessoa da equipa.
```

- Sem o trailer, o gerador limpa as referências internas (`00X USn —`) do
  assunto e usa o que sobra.
- **`Changelog: interno`** esconde a entrada: infraestrutura, ferramentas de
  desenvolvimento, bugs que nasceram e morreram entre deploys, refactors
  disfarçados de `fix`. Ninguém lá fora deu por eles.

**Nas issues (repo sem `docs/EM-CURSO.md`, spec 040) não há linha a encolher.**
A PR da US leva `Closes #<sub-issue da US>` na descrição, e a da última US
também `Closes #<issue da spec>`; ao fecharem, o quadro atualiza-se sozinho.
Sem issue (trabalho pedido no chat), a PR não inventa uma.

**A US sai do EM-CURSO no mesmo commit** (repo que ainda tem o ficheiro). Na secção "Specs por implementar"
do `docs/EM-CURSO.md` (`/metodo:em-curso`), a US implementada sai da linha
da spec; no commit da última que faltava, a linha sai toda. Uma US que leva
várias PRs só sai no commit que a dá por feita. Se a spec não tem linha
(é anterior a esta regra), não se cria — segue-se sem ela.

**A versão** não se sobe numa US: sobe no fim, dentro da PR, como último
commit (`chore: versão X.Y.Z`, com `versao.py subir`), e numa sessão de lote
quem a sobe é o lançador — regra única na `/metodo:release`, passo a passo no
`/metodo:pr`.

## Push: um por US, não por commit

Spec 039. Os commits ficam **locais** até a US estar verde (a verificação do
repo — `npm run ci` ou o que o `AGENTS.md` (ou `CLAUDE.md`) disser — a passar, ACs conferidos),
e a branch sobe **num só push**. Porquê: cada push para a branch de uma PR
corre a CI inteira nos runners (`synchronize`); cinco pushes são cinco CIs, e
cada uma é espera e um job na fila quando há muitas sessões. Depois de a PR
estar aberta, os pushes seguintes são só os das correções pedidas na revisão
ou na CI. O guarda que bloqueia um `git push` sem verificação feita (marcador
por árvore) é a spec 033, US3: esta regra é a parte que não depende dele —
com ou sem guarda, não se faz push a meio.

## Resposta

O que ele lê no fim, pelo guia `escrita.md` do plugin (que não se repete aqui): até 10 linhas, fora as listas que ele tem de percorrer.

- 1.ª linha: o resultado (`US2 — perguntas no chat: feita, CI verde`, ou `US2 — perguntas no chat: feita, CI vermelho: <o quê>`).
- **Espera por ti**: o que ele decide ou faz, com o link da PR.
- **A seguir**: a próxima US, ou `/metodo:pr`, numa linha.

## Antes de dar por terminado

A verificação corre **dentro da fila da máquina** (spec 033): muitas sessões
a verificar ao mesmo tempo enchem o CPU do servidor, e a fila só deixa correr
algumas de cada vez. A partir da pasta desta skill, o prefixo é
`../../hooks/fila.sh <comando>`.

- **No servidor**, com o script `verificar:local` no `package.json` (lint,
  tipos e os testes do que mudou desde a `origin/main`): corre-se
  `fila.sh npm run verificar:local`. A suite inteira e o `build` ficam só para
  a CI — não se corre o `npm run ci` inteiro. O CPU é partilhado.
- **Sem ele**, como até aqui: `fila.sh npm run ci` (ou o `scripts/verificar.sh`
  do repo). É o mesmo que o CI corre, pela mesma ordem; só `check` + `test`
  deixa passar o que só rebenta no `build`.
- **Numa sessão de nuvem** a regra está escrita, não é um recado: antes do
  push, junta a `origin/main` e corre pela fila (`fila.sh`, para ficar o
  marcador do guarda do push) o comando que o repo declara no `CLAUDE.md` (ou
  `AGENTS.md`) na linha `Verificação na nuvem: <comando>`. **Sem essa linha, ou
  se a suite completa não corre no contentor por causa do AMBIENTE (base de
  dados, locale, binários) e não do código**, não a repitas em ciclo: corre pela
  fila o lint, os tipos e os testes do que mexeste, faz o push, e a CI do GitHub
  é o árbitro. No máximo duas tentativas da suite completa; a descrição da PR
  (ou o resumo para o lote) diz o que não correu localmente e porquê.
  **Nunca mais de uma US por empurrar**: o contentor é efémero, por isso, depois
  de cada US verificada, push.

Depois, `/metodo:pr`. Os commits ficam locais até a US estar verde: a branch
sobe num só push por US (cada push numa PR aberta repete a CI). Numa sessão
lançada com lote (`pr: unica`), o push é o fim: não há PR, e o resumo vai ao
lançador (`/metodo:pr`, «Sessão de um lote»).

### Só se afirma o que se viu

O hook `Stop` garante o `npm run ci`; o resto depende de não se dizer mais do
que se verificou:

- **"Passa"** só com o resultado desta vez à frente. "Deve passar", "parece
  resolvido", "em princípio" não são estados — ou se corre, ou se diz que não
  se correu.
- **Bug corrigido** quer dizer que o sintoma original deixou de acontecer: o
  teste que o reproduzia, e, se era visível na app, a app (`/metodo:correr`).
  "Mudei o código" não é corrigido.
- **Teste de regressão**: tirar a correção, ver o teste falhar, repô-la.
  Senão não se sabe se ele apanha o bug.
- **Trabalho de um sub-agente**: ver o diff e correr os testes. O relatório
  dele diz o que ele acha que fez.
- **User Story feita**: reler os Acceptance Criteria e confirmar um a um.
  Testes verdes não provam que se fez o que a spec pedia.
