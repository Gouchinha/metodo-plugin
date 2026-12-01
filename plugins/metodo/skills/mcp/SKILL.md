---
name: mcp
description: Criar ou atualizar a ferramenta MCP de uma funcionalidade na mesma PR — regra permanente em todos os repos. Usar ao acrescentar ou alterar uma action num +page.server.ts, ao mexer em src/lib/server/mcp/, ou quando o cobertura.spec.ts falhar.
paths:
  - 'src/routes/**/+page.server.ts'
  - 'src/lib/server/mcp/**'
---

# Toda a funcionalidade tem de estar exposta ao MCP

Cada app tem um MCP server próprio em `src/lib/server/mcp/`, que expõe as
ações da app como ferramentas para assistentes de IA.

**Sempre que se cria ou altera uma funcionalidade, a ferramenta MCP
correspondente é criada ou atualizada na mesma PR — nunca fica para depois.**

O `AGENTS.md` (ou `CLAUDE.md`, num repo que ainda não converteu) do repo diz o que é específico dele (ex.: MCP só de leitura,
nunca escrever no Firefly III sem confirmação, as mesmas verificações de
permissões por papel). Isso prevalece sobre o que está aqui.

## Ao acrescentar ou alterar uma action num `+page.server.ts`

1. **Criar ou atualizar a ferramenta** em
   `src/lib/server/mcp/ferramentas/<domínio>.ts`, com o mesmo nível de
   validação e as mesmas verificações de permissões da UI.
2. **Lógica não-trivial vai para `src/lib/server/domain/`** e é usada nos dois
   sítios — a action e a ferramenta — em vez de duplicada.
3. **Ligar a action à ferramenta** para o `cobertura.spec.ts` as encontrar.
   Ver no repo como ele faz a correspondência: pelo campo `action` da
   ferramenta (`'/rota#nomeDaAction'`), ou por um mapa no próprio
   `cobertura.spec.ts`.
4. **Se genuinamente não puder passar pelo MCP** (upload de binário, ação
   destrutiva que precisa de confirmação escrita na app, MCP só de leitura),
   registá-la como exclusão (`EXCLUSOES` em `registo.ts`, ou onde o repo as
   tiver) **com o motivo escrito**.

O `cobertura.spec.ts` compara as actions reais das rotas com o registo:
acrescentar uma action sem tocar no MCP faz `npm run test` falhar. **Não se
contorna o teste** — ou se cria a ferramenta, ou se justifica a exclusão.

## Numa spec nova

Assumir que as User Stories vão ter ferramentas MCP, e dizê-lo na spec. Se
alguma não puder, o motivo fica escrito na spec.
