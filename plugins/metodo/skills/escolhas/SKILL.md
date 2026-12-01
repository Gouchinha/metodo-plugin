---
name: escolhas
description: As escolhas do método (spec 038) — que runner, que ambiente, se a PR leva preview, que modelo, que estratégia de PR, o modo da sessão (ciclo ou seguido), o merge (dele ou automático) e a ronda (se cada spec nova fica autorizada para a ronda noturna). Usar quando uma skill ou uma decisão depende de uma escolha (ler o valor e dizer de onde veio), quando falta valor (perguntar uma vez e guardar), e quando ele pergunta «que escolhas tenho?» ou pede para mudar uma.
---

# Escolhas do método

> **Outro agente:** sem `AskUserQuestion`, pergunta no chat, numerada (`1.`, `2.`), com as opções por letra (`1a`, `1b`), e espera a resposta.

Uma escolha é uma chave com opções fechadas. O catálogo vive no plugin:
`python3 <plugin>/escolhas.py catalogo` (a partir desta pasta,
`../../escolhas.py`). Uma escolha nova entra só no `CATALOGO` desse script.

## Ler o valor

`escolhas.py valor <chave>` imprime `<valor> (<origem>)`. Manda, por esta
ordem, o primeiro que existir:

1. **sessão** — dito no prompt ou pelo lançador: `--sessao <chave>=<valor>`
   (repetível). Vale só para essa sessão e não se guarda.
2. **variável** — `METODO_<CHAVE>` (`-` vira `_`), no ambiente da sessão.
3. **repo** — `docs/escolhas.md`.
4. **global** — `escolhas.md` do plugin.
5. **nenhum** — sai com código 3 e imprime `nenhum`: ver «Perguntar».

Um valor fora das opções, em qualquer sítio, sai com código 2 e a lista das
válidas: nunca se adivinha o que ele quis.

**Quando uma escolha decide alguma coisa na sessão, diz-se numa linha**, com a
origem — `escolhas.py linha <chave>` escreve-a («Runners: servidor, do
repo») — para ele ver logo se não era isso que queria.

**Ambiente** (spec 038 US5): `escolhas.py ambiente [--motivo docker|servidor|sem-nuvem]`
decide onde corre uma sessão. Um motivo fixo da 035 manda sempre (servidor, e a
linha diz o motivo, não a escolha); sem motivo vale a escolha; sem valor, o
«na dúvida, nuvem» da 035. `sem-nuvem` só se diz quando o `list_environments` não
tem nenhum ambiente chamado `nuvem` (um só serve todos os repos). Precisar de
preview **já não é motivo** para o servidor: é a escolha `preview`. Quem usa o
`ambiente` é o lançador (que pode correr no servidor ou na nuvem).

**Preview**: `preview` (`sim` | `nao`) diz se a PR final de um item leva a label
`preview`, que o servidor apanha de 5 em 5 minutos, venha a PR de onde vier.
Não tem valor de fábrica: sem valor, `escolhas.py efetivo preview` diz a
regra («sim em repos com previews declarados, nao nos outros») e é o lançador
que a aplica ao repo do item. Quem a usa é o lançador, que mostra
`· com preview` na linha do item.

**Sem valor, cada skill faz o que fazia** (o global não traz valores de
fábrica): `escolhas.py efetivo <chave>` dá o valor com a origem, ou o que vale
hoje sem valor (`por-feature (sem valor: como hoje)`). Quem o usa: o
lançador (`pr`, `ambiente`), o Worker da 024 (`runners`, lê o ficheiro do
repo e o global pela API do GitHub, não esta CLI) e a guarda da 026.

**Ronda**: `ronda` (`perguntar` | `nao` | `sim`) diz se cada spec nova fica
autorizada para a ronda noturna. `nao` e `sim` calam a pergunta da skill
`ideia` (escreve `**Ronda:** não.` ou `**Ronda:** sim.`); `perguntar`, ou sem
valor, mantém a pergunta em cada spec. **Não se guarda no global** (decisão
dele, 2026-12-01): o lançador pergunta-a, com o modo e o merge, uma vez em cada
lançamento e passa-a às sessões que lança (`Ronda: <valor>` no prompt); numa
sessão aberta à mão, a skill `ideia` pergunta.

**Modelo da implementação** (spec 038 US7): `escolhas.py guarda-modelo` é o
que a guarda da spec 026 consulta antes de negar código escrito fora do
Sonnet. Sai **0** com a guarda ativa (`sonnet` ou sem valor: é a regra da 026)
e **4** com ela desligada (`o-da-conversa`: o código pode ser escrito no modelo
da conversa); qualquer outro código (valor inválido: 2, falha) conta como
guarda ativa, e **só o 4 a desliga**. Imprime a linha que a sessão diz
(«Modelo da implementação: o da conversa, do repo»). A guarda só vê a
variável, o repo e o global (o prompt da sessão não chega a um hook): um
«esta sessão: o da conversa» vale para as skills (`/metodo:us`), não para a
guarda. Para a guarda, usa-se a variável ou o repo.

**Modo, merge e ronda** (decisão dele, 2026-12-01): o `escolhas.md` global
**não guarda** valores de `modo`, `merge` nem `ronda` — nada fica decidido para
sempre. O `/metodo:lancador` pergunta-os, em branco, uma só vez por lançamento,
e as sessões lançadas recebem-nos no prompt (nível «sessão») e nunca os
perguntam. Numa sessão aberta à mão, o «Perguntar» abaixo vale como antes.
Quem os quiser fixos pode guardá-los no repo (`--repo`) ou em variável, mas o
lançador não os lê como sugestão.

## Perguntar (só quando não há valor)

Pergunta-se **só** quando `escolhas.py valor <chave>` diz `nenhum`. Com valor
em qualquer dos quatro sítios, não se pergunta: diz-se a linha e segue-se.

1. Junta as chaves de que o trabalho precisa e corre
   `escolhas.py faltam <chave> ... [--sessao chave=valor ...]`. Cada linha
   impressa é uma escolha em falta, com as opções (a sugestão primeiro) e
   quando a sugestão muda.
2. **Uma só ronda** de `AskUserQuestion`, não uma de cada vez: uma pergunta
   por escolha em falta (sugestão como primeira opção, marcada «Recomendada»)
   e, na mesma ronda, **onde guardar**: «só neste repo» ou «para todos».
   Para `modo` e `merge` (as linhas de `faltam` com `guardar:`) a pergunta tem
   três opções, com «só esta sessão» primeiro e recomendada.
3. Guarda cada resposta e não volta a perguntar:
   - **só neste repo**: `escolhas.py guardar <chave> <valor> --repo`
     (escreve `docs/escolhas.md`, que vai no commit do repo);
   - **para todos**: `escolhas.py guardar <chave> <valor> --global --kit
     <clone do claude-kit>` e abre PR no claude-kit — a sessão pode estar
     noutro repo, e o plugin instalado é uma cópia que não se edita.
   - **só esta sessão** (`modo` e `merge`): `escolhas.py guardar <chave>
     <valor> --so-sessao`. Não escreve ficheiro: valida e diz o que a sessão
     passa a usar. A sessão junta `--sessao <chave>=<valor>` às chamadas que
     leem valores (`valor`, `linha`, `efetivo`, `faltam`, `listar`). Nas
     outras chaves sai 2, e com `--kit` ou `--porque` também.
   As duas primeiras levam a data; `--porque "…"` guarda o motivo, se ele o deu.

Até ele responder, cada skill continua a fazer o que faz hoje sem valor.

## Ver e mudar

- «Que escolhas tenho?» → `escolhas.py listar`: a tabela das oito, com o
  valor e a origem neste repo. Ao lado dos runners diz que só contam o repo e
  o global (o Worker da spec 024 não vê variáveis nem sessões). Mostra-se a
  tabela como vem, sem a reescrever.
- «Muda runners para servidor neste repo» → `escolhas.py guardar runners
  servidor --repo` (ou `--global --kit <clone>`, ver acima). Valida contra o
  catálogo, escreve a linha com data e **substitui** a anterior da chave.
- Se uma variável `METODO_<CHAVE>` ativa tapa o que ele acabou de mudar, o
  script avisa («a variável METODO_RUNNERS continua a mandar neste
  ambiente»). Repete-se o aviso a ele: a mudança só pega depois de tirar a
  variável do ambiente.
