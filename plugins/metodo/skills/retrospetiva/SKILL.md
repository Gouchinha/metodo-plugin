---
name: retrospetiva
description: Rever uma feature acabada contra a sua spec e contra o que ficou no git — cada Acceptance Criterion com prova, desvios, o que entrou sem ser pedido, o que nenhuma PR sozinha mostrava, MCP e lacunas de teste — e acabar com um veredicto e ações propostas. Usar quando as User Stories de uma spec em docs/features/ estiverem todas implementadas, ou quando ele pedir a retrospetiva ou perguntar como ficou uma feature.
---

# Retrospetiva de uma feature

Cada PR foi revista sozinha. A retrospetiva olha para a feature inteira, de
uma vez, e pergunta: **ficou o que a spec pedia?** E o que é que nenhuma
revisão de uma PR podia ver: as fronteiras entre User Stories, a lógica
repetida em duas PRs, o desvio que se foi acumulando.

**Todo o achado tem fonte** — `ficheiro:linha`, commit ou PR. O que não se
consegue apontar (uma causa inventada, um padrão que o diff não mostra) não é
achado: cai.

Esta skill **só lê e propõe**. Não corrige, não mexe na spec nem no
quadro de pendentes (issues, ou o EM-CURSO) sem ele decidir.

## 0. Antes

- Pull (`git fetch` e `git pull --ff-only`): avaliar contra a `main` velha é
  avaliar outra coisa.
- Qual feature: a que ele disse, ou a spec cujas User Stories estão todas
  implementadas. Se ele trouxer preocupações ("a US4 foi à pressa"),
  pesam-se onde se olha — mas só viram achado com fonte.

## 1. Inventário

Para cada User Story da spec `docs/features/00X-*.md`:

```bash
# commits de cada US — o ([^0-9]|$) impede que US1 apanhe US10–US19
git log origin/main --format='%h %ad %s' --date=short -E --grep='00X USn([^0-9]|$)'
# a PR de cada commit (REST, porque o gh do servidor é antigo)
gh api 'repos/{owner}/{repo}/commits/<hash>/pulls' --jq '.[].number'
# fixes que vieram depois: os que citam a feature, e os que tocam nos ficheiros dela
git log origin/main --format='%h %s' --grep='^fix' --grep='00X' --all-match
git log origin/main --format='%h %s' --grep='^fix' -- <ficheiros que a feature mudou>
```

- US sem commit → **não implementada**.
- A lista de commits da feature é a que sai daqui. Não é um intervalo da
  `main`: entre o primeiro e o último há trabalho de outras features.
- Onde falta prova (sem commit identificável, sem PR), escreve-se o que
  faltou: "não verificado" não é o mesmo que "verificado e limpo".

## 2. Análise

**a. Cada Acceptance Criterion, um a um.** Para cada um, a prova: o teste que
o cobre (`ficheiro:linha`, e que asserção), ou o comportamento visto na app
(`/metodo:correr`). Critério sem prova é achado, mesmo que pareça feito.

**b. Decisões tomadas.** O código respeita cada uma? Uma decisão contrariada
em silêncio é achado.

**c. Spec contra código, nos dois sentidos.** O que a spec diz e o código
não faz; e o que o código faz e a spec não pediu (âmbito a mais). Onde não
batem certo, não se escolhe uma das versões: pergunta-se a ele qual vale.

**d. O que nenhuma PR mostrava.** Olhando para o diff da feature inteira —
os commits do inventário, não um intervalo da `main`:

- a mesma lógica em duas User Stories, em vez de em `src/lib/server/domain/`;
- a mesma coisa feita de duas maneiras;
- ficheiros que só cresceram, US após US;
- as fronteiras: a US7 partiu ou ignorou o que a US3 fez?

**e. MCP.** Cada US tem a sua ferramenta, ou a exclusão com motivo
(`/metodo:mcp`).

**f. Lacunas de verificação na feature inteira.** O sub-agente de
`../pr/lacunas.md`, com a **lista de commits** da feature (não um intervalo),
a spec como fonte das afirmações — e com a indicação de olhar sobretudo para as fronteiras entre
User Stories, que nenhuma sessão viu dos dois lados.

**g. Correr.** Se a feature mudou o que se vê, percorrer os fluxos na app
(`/metodo:correr`), telemóvel primeiro. Testes verdes não substituem isto.

**h. Processo.** Os `fix:` que vieram depois de cada US dizem onde a revisão
ou os testes não chegaram. Um erro que se repetiu → `/metodo:licao`.

Juntar no fim: o mesmo problema visto de dois ângulos é um achado só.

## 3. Veredicto

Contra os Acceptance Criteria:

- **Aceite** — todos com prova, nada por fazer.
- **Aceite com pendentes** — o essencial está; o que falta está listado.
- **Não aceite** — falta uma US, ou um critério que importa não está cumprido.

US por implementar obriga a **não aceite**. O veredicto é proposta: quem
decide é ele.

## 4. Mostrar e propor

Uma feature citada pelo número leva também o nome e a sessão que a tem
(`015 — versão do plugin no arranque (SKILL 2)`): regra «Números no chat»
do hook de arranque, specs 016 e 052.

Curto, para ler no telemóvel:

1. **Veredicto**, numa frase, à cabeça.
2. **Critérios sem prova** e **desvios da spec**, com a fonte.
3. **O que nenhuma PR mostrava** e as **lacunas**.
4. **Ações propostas** — para cada achado, um destino, em escolha múltipla:
   - corrigir já (uma PR, pelo `/metodo:us`);
   - pendente no quadro (uma issue com a label de vez, ou o EM-CURSO), com
     detalhe para retomar;
   - "Ideias para complementar" da spec;
   - descartar — decisão dele.

Com o que ele decidir: aplica-se o destino de cada achado e, se a aceitar,
marca-se a spec como implementada, à maneira que o repo já usa (ex.:
"Implementada a <data>"). A retrospetiva não fica guardada num ficheiro à
parte: o que importa passa para a spec, o quadro de pendentes ou as ideias (issues), e o resto já
está no git.
