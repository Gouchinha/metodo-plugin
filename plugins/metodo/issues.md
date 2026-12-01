Issues do método (spec 040). Guia que as skills `ideia`, `em-curso`, `lancador`, `pendentes`, `fecho`, `us`, `pr`, `licao`, `release` e `retrospetiva` seguem; não se repete nelas.

## Que regime vale

- **Repo sem `docs/EM-CURSO.md` nem `docs/ideias.md`**: regime das **issues** (este guia).
- **Repo com um dos dois** (ainda não migrado, US7): regime dos **ficheiros** (`docs/ideias.md` e `docs/EM-CURSO.md`), como cada skill já descreve. Num repo migrado os dois ficheiros já não existem.

Nunca se escreve nos dois: o regime é o do repo onde se trabalha. Na janela da migração (do `migrar-issues.py --executar` até ao merge da PR que apaga os ficheiros) o repo ainda tem os ficheiros, e nenhuma sessão escreve neles nem o lançador lança.

## Labels (iguais em todos os repos, `scripts/issues-labels.sh`)

| Label | Quer dizer |
| --- | --- |
| `vez:tua`, `vez:minha`, `vez:terreno`, `vez:app` | de quem é a vez (as secções do antigo EM-CURSO) |
| `ideia`, `bug`, `pergunta`, `spec`, `us` | o tipo (os issue types só existem em organizações) |
| `em-curso` | reservado: há uma sessão a trabalhar nisto |

A vez passa-se trocando a label. O Project «Pendentes» só serve para ver: nada do que o Claude muda vive nele.

## Como se lê e escreve

- **Nuvem**: o MCP do GitHub, ou `gh api` (REST) quando não há MCP; `gh issue`/`gh pr` são recusados lá. **Servidor**: o MCP, `gh api` ou o `gh`.
- Listar com filtro e só o que se vai usar: `list_issues` com `state: OPEN`, `labels: [...]` e `fields: ["number","title","labels","created_at"]` (sem `body`, que é o que pesa; lê-se o corpo só da issue em que se vai trabalhar, com `issue_read`).
- Criar e mudar: `issue_write` (`create`/`update`; fechar com `state: closed` e `state_reason`). Comentar: `add_issue_comment`. Sub-issues: criar com `issue_write` e `parent_issue_number`, ou ligar com `sub_issue_write`.
- Fechar: **feito** = `completed`; **descartado** = `not_planned`, com um comentário que diz o motivo e a data. Não se apagam issues.

## A issue `ideia` (captura, US2)

Entra aberta, só com a label `ideia`, sem perguntar o tipo; a triagem é do `/metodo:ideia`.

- **Título**: o texto da ideia numa linha, cortado numa fronteira de palavra a 80 caracteres, com `…`.
- **Corpo**: o texto completo, `Capturada em: AAAA-MM-DD`, `Origem: app|extensão|Tasker|MCP`, os anexos e, ao fim, `<!-- envio: <uuid> -->`: um envio repetido com o mesmo id não cria outra issue.
- **Anexos**: continuam commitados em `docs/ideias/` e o corpo liga-os com `[imagem 1](../blob/main/docs/ideias/<nome>)`. A issue e o commit dos anexos saem da mesma ação.

`plugins/metodo/hooks/issues.py` tem este formato em código (`titulo`, `corpo_ideia`, `marcador`); as ferramentas de captura dos outros repos (MCP do taskmanager, ideiasextension, n8n) seguem o mesmo.

## `Closes #N`

A PR que conclui um pendente leva `Closes #N` na descrição, e a issue fecha no merge. Uma PR de uma US leva `Closes #<sub-issue>`; a da última US leva também `Closes #<spec>`. Sem issue (trabalho pedido no chat) a PR não inventa uma. Feito em parte: a issue fica, com o corpo reescrito para dizer só o que falta.
