---
name: despachar
description: Despachar pendentes a meio de qualquer sessão (spec 058) — `/metodo:despachar minha` mostra o que é a vez do Claude, ele escolhe um e a sessão reserva-o e fá-lo ali; `/metodo:despachar tua` percorre com ele, um a um no chat, as decisões e os passos dele, e escreve cada resposta na issue. Usar quando ele chamar /metodo:despachar, ou pedir para fazer agora um pendente, ou para despachar as decisões dele.
---

# Despachar pendentes

O `/metodo:pendentes` mostra; este faz. `minha` é o lado do Claude, `tua` o
dele. Sem argumento, pergunta qual (escolha múltipla).

Só o repo da sessão; na raiz `~/repos` do servidor, todos os repos com
issues do método, um bloco por repo (o trabalho de um item faz-se na pasta
desse repo). Só despacha no regime das issues (guia `issues.md` do plugin):
num repo ainda com o `docs/EM-CURSO.md` mostra o lado pedido, como o
`/metodo:pendentes`, e diz que o repo ainda não migrou.

## A lista

`<plugin>` é a pasta dois níveis acima desta skill. Primeiro `git fetch`
(e `git pull --ff-only` se a branch o permitir), depois:

    python3 <plugin>/despachar.py lista --lado <minha|tua> --repo <dono/repo> --onde <nuvem|servidor>

`--onde servidor` numa sessão no servidor, `nuvem` numa sessão de nuvem.
Sem `gh` que responda, as issues lêem-se pelo MCP do GitHub (`list_issues`,
`state: OPEN`, sem `body`, a paginar até ao fim) para um ficheiro no scratchpad e passa-se
`--issues <ficheiro>` em vez de `--repo`. A ordem é a do script: não se
reordena à mão.

## `minha`: ele escolhe, a sessão faz

1. Mostra a lista (linguagem de negócio, cada item com o número e o nome,
   regra «Números no chat»). As **reservadas** (`em-curso`) mostram-se mas não
   se oferecem: outra sessão tem-nas. Na nuvem, as `vez:servidor` não se
   oferecem (são de uma sessão no servidor).
2. Ele escolhe um: lista no chat e seletor (spec 025), as três primeiras da
   ordem como opções e a primeira recomendada; «Other» serve para outro
   número. As opções são as três primeiras **não reservadas** (e, na nuvem,
   sem `vez:servidor`): nunca se recomenda uma que não se oferece.
3. **Antes de pegar**, a sessão não deixa nada para trás: trabalho por
   commitar ou por empurrar da tarefa anterior vai em commit e push (ou
   pergunta-lhe, se não for claro de que é). Um item novo começa numa branch
   nova a partir da `origin/main` (`python3 <plugin>/branch.py renomear`
   numa sessão de nuvem, como no `/metodo:us`).
4. **Reserva**: label `em-curso` na issue e um comentário curto a dizer que
   sessão a tem (com o rodapé do Claude, guia `issues.md`). Se entretanto
   alguém a reservou, volta ao passo 2.
5. Lê o corpo **e os comentários** (as respostas dele estão lá) e segue o
   caminho de sempre:
   - `ideia` → `/metodo:ideia`;
   - `spec` ou `us` → `/metodo:us`;
   - `bug` → `/metodo:depurar`;
   - outra `vez:minha` → faz o que a issue pede, pela skill que couber.

   Modo e merge pelas escolhas (spec 042), como numa sessão aberta à mão.
6. Entrega pelo `/metodo:pr`: a PR leva `Closes #N` se fizer tudo o que a
   issue pede, `Refs #N` se não. **Se abandona** o item, tira a `em-curso` e
   diz porquê num comentário.

## `tua`: um a um, no chat

Percorre a lista do lado `tua`, pela ordem, **um de cada vez**. Ele pode parar
quando quiser («chega», «paro aqui»).

De cada um: lê o corpo e os comentários e mostra-o curto (o que é, onde se
faz, o contexto que o corpo liga), e pergunta, em lista no chat e no seletor
(spec 025):

- **Decisão** (as opções vêm no corpo): a pergunta com as opções do corpo, a
  recomendada marcada, mais «saltar» e «descartar».
- **Passo** (ação dele, `vez:terreno`, `vez:app`): «já fiz», «falhou (diz o
  quê)», «saltar».

O que ele diz fica na issue, sempre com o rodapé do Claude:

| Resposta | Na issue |
| --- | --- |
| uma opção (ou texto dele) numa decisão | comentário com a resposta dele, citada, e a data; a label passa de `vez:tua` a `vez:minha` (é o Claude que a troca: o workflow `pendentes` não toma um comentário com rodapé por resposta) |
| «já fiz» | comentário curto e fecha como `completed` |
| «falhou» | comentário com o que falhou; passa a `vez:minha` (sai a label de vez que tinha: `vez:tua`, `vez:terreno` ou `vez:app`) |
| «descartar» | comentário com o motivo e a data; fecha como `not_planned` |
| «saltar» | nada muda |

As `vez:servidor`, na nuvem, só se mencionam no fim («Só no servidor»): não se
percorrem.

## Resposta

O que ele lê no fim, pelo guia `escrita.md` do plugin (que não se repete aqui): até 10 linhas, fora as listas que ele tem de percorrer.

- 1.ª linha: o resultado (`#175 — pendentes por lado: reservado, a seguir a spec`, ou `Teus pendentes: 3 respondidos, 1 fechado, 2 saltados`).
- **Espera por ti**: o que ficou por responder ou o que a entrega pede (link da PR).
- **A seguir**: `/metodo:despachar minha` se alguma passou a `vez:minha`; senão, o passo seguinte do item.
