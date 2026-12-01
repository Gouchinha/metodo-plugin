---
name: depurar
description: Encontrar a causa de um bug antes de o corrigir — reproduzir, comparar com o que funciona, uma hipótese de cada vez, e parar ao fim de três tentativas falhadas. Usar sempre que aparecer um bug, um teste a falhar, um build ou um deploy partido, ou um comportamento inesperado, antes de propor qualquer correção.
---

# Depurar

**Nenhuma correção antes de se saber a causa.** Corrigir o sintoma deixa a
causa viva: o bug volta noutro sítio, ou volta igual na semana seguinte, e a
correção falhada ainda fica no código a confundir quem vem a seguir.

Vale sobretudo quando parece simples, quando há pressa ou quando já se
tentou uma coisa e não deu — é aí que se adivinha. Investigar é mais rápido
do que tentar às cegas.

Isto é a primeira metade de um fix. A segunda — o teste que o reproduz, a
correção, o commit — é a do `/metodo:us`.

## Quem escreve o código

Spec 026. Achar a causa (ler, reproduzir, comparar, as hipóteses dos passos
1 a 3) corre no modelo desta sessão, seja ele qual for. Instrumentar um
ficheiro de código já é editar código: fora do Sonnet, pede-se ao
sub-agente.

A correção e o teste que reproduz o bug saem pelo Sonnet:

- **sessão em Sonnet**: no fio principal, como no passo 4;
- **sessão noutro modelo** (Opus, Fable, Haiku): por **um sub-agente
  `Agent` com `model: "sonnet"`**, uma chamada por fix, com o prompt que a
  secção «Quem escreve o código» do `/metodo:us` descreve, mais a causa
  confirmada e como se reproduz. O fio principal confere o diff e os testes,
  e as perguntas que surjam a meio voltam a ele.

A guarda `hooks/so-sonnet-implementa.py` nega edições a código e testes
feitas fora do Sonnet.

## 1. Perceber o que se passa

1. **Ler o erro até ao fim** — a stack trace inteira, os avisos de antes, o
   ficheiro e a linha. Muitas vezes a resposta já lá está.
2. **Reproduzir.** Os passos exatos, e se acontece sempre. Se não se
   consegue reproduzir, junta-se mais informação; não se adivinha.
   - Bug em produção: reproduzir primeiro em local, o mais perto possível
     do que corre lá — nos managers, o build (`/metodo:correr`, "Preview do
     que vai para produção"), porque o `npm run dev` esconde o que só
     rebenta no build; no `asdecopos`, o que a skill `run` dele indicar.
   - Logs de produção: no `asdecopos`, a observabilidade dos Workers (as
     ferramentas MCP do Cloudflare). Nos managers, os containers são do
     `gouchinha` e esta conta não tem Docker — se o log fizer falta, diz-se
     isso em vez de adivinhar o que lá estaria.
3. **Ver o que mudou** — `git log`, o diff desde a última versão boa,
   dependências, `.env`, versão do Node. Se há uma versão boa e uma má
   conhecidas, `git bisect` encontra o commit.
4. **Em sistemas com várias camadas** (formulário → action → domínio → base
   de dados; CI → build → deploy), instrumentar **cada fronteira** — o que
   entra e o que sai — e correr uma vez para ver **onde** parte, antes de
   olhar para o porquê.
5. **Seguir o valor errado para trás.** O erro aparece fundo na pilha; a
   causa está a montante. Perguntar "quem chamou isto com este valor?" até
   chegar à origem, e corrigir lá. Quando não dá para seguir à mão,
   `console.error('DEBUG', { valor, stack: new Error().stack })` logo antes
   da operação que falha (`console.error`, porque nos testes o resto pode
   não aparecer).

A instrumentação é para esta investigação: sai toda antes do commit
(`git diff | grep DEBUG`). Numa action ou numa ferramenta MCP, ficava a
escrever nos logs de produção, a cada pedido, valores que podem ser tokens
ou dados pessoais.

## 2. Comparar com o que funciona

- Procurar no repo, ou noutro manager, código parecido que funciona. Os
  managers partilham a mesma forma; muitas vezes o mesmo problema já está
  resolvido ao lado.
- Listar **todas** as diferenças entre o que funciona e o que não, por mais
  pequenas. "Isso não pode importar" é a suposição que esconde o bug.
- Se se está a seguir um padrão (documentação, exemplo), lê-lo inteiro, não
  na diagonal.

## 3. Uma hipótese de cada vez

- Escrever a hipótese: "acho que a causa é X, porque Y".
- Testá-la com a **mudança mais pequena** que a confirme ou desminta. Uma
  variável de cada vez.
- Não deu → hipótese nova, com o que se aprendeu. **Não se empilham
  correções** umas em cima das outras: tira-se a que não resultou.
- Não se percebe → dizê-lo ("não percebo porque X"), e investigar mais ou
  perguntar. Fingir que se sabe sai caro.

## 4. Corrigir

Com a causa confirmada, segue o `/metodo:us`: primeiro o teste que reproduz
o bug, e vê-se a falhar; depois **uma** correção, na causa. Nada de "já
agora" nem de refactors à boleia — isso vai noutro commit, ou noutra PR.

Se a causa foi um valor inválido que atravessou várias camadas, a correção
é na origem. Validar também à entrada do servidor (a action, a ferramenta
MCP) só se justifica se esse valor puder voltar a chegar por outro caminho —
não se espalham verificações por todas as camadas "por segurança".

### Três tentativas falhadas: parar

Tentativa é uma correção dada como solução que afinal não resolveu — as
experiências pequenas do passo 3 não contam. Se três correções não resolveram — ou cada uma faz aparecer um problema
noutro sítio — o problema provavelmente não é o bug, é o desenho. **Não se
tenta a quarta.** Para-se e leva-se a ele o que se investigou, o que se
tentou e porque falhou, e as opções em escolha múltipla (continuar a
investigar, mudar o desenho, contornar e registar).

### Quando não há causa no código

Às vezes é mesmo de fora: rede, um serviço externo, o relógio. Antes de
concluir isso, desconfiar — quase sempre é investigação incompleta. Se for
mesmo, fica dito na PR o que se investigou, e trata-se o caso (repetir,
timeout, mensagem de erro clara) em vez de o esconder.

## Resposta

O que ele lê no fim, pelo guia `escrita.md` do plugin (que não se repete aqui): até 10 linhas, fora as listas que ele tem de percorrer.

- 1.ª linha: o resultado (`Bug reproduzido, não corrigido`, ou `Bug corrigido: <o sintoma que deixou de acontecer>`).
- **Espera por ti**: a decisão dele, se parou nas três tentativas ou a causa é de fora.
- **A seguir**: o próximo passo, numa linha.

## Sinais de que se está a adivinhar

Voltar ao passo 1 quando (e, se já vão três correções falhadas, não voltar:
parar, como em "Três tentativas falhadas"):

- se propõe uma correção sem ter reproduzido o bug;
- "vou só experimentar mudar X";
- se mudam duas coisas de uma vez para ver se passa;
- "provavelmente é X" sem prova;
- ele pergunta "isso está mesmo a acontecer?" ou "estás a adivinhar?" — é
  porque se afirmou sem verificar.

## Casos que se repetem

### Teste que falha só com os outros

Passa sozinho e falha acompanhado: algum teste deixa estado para trás. Com
Node 22 (`/metodo:correr`) — na v18 o vitest nem arranca. Os exemplos são
do vitest; no `playlistextension` o runner é o `node:test`
(`node --test <ficheiro>`) e o padrão dos ficheiros é o dele.

- **Dentro do mesmo ficheiro** — passa com `npx vitest run <ficheiro> -t
  '<nome>'` e falha com o ficheiro inteiro: é estado do módulo, um
  `vi.spyOn` sem `restore`, um mock que ficou. Ir juntando os testes
  vizinhos até falhar.
- **Entre ficheiros** — o vitest isola cada ficheiro, por isso mocks e
  variáveis de módulo não passam de um para outro. O que passa é o que vive
  fora do processo: base de dados em disco, ficheiros, uma porta. Correr só
  dois ficheiros (`npx vitest run <a> <b>`) e partir a lista ao meio até
  sobrar o par.

Se o sintoma é um ficheiro ou pasta que aparece, apagá-lo e correr os
ficheiros de teste um a um até voltar a aparecer:

```bash
rm -rf <o-que-aparece>
for f in $(git ls-files '*.spec.ts' '*.test.ts'); do
  npx vitest run "$f" > /dev/null 2>&1 || echo "falhou ou não correu: $f"
  [ -e <o-que-aparece> ] && { echo "foi: $f"; break; }
done
```

Se todos dizem "não correu", é o ambiente (Node, dependências), não o teste.
A correção é o teste que contamina limpar o que criou — não pôr o que falha
a limpar o estado dos outros.

### Teste intermitente

Quase sempre é um tempo adivinhado (`setTimeout`, `sleep`,
`page.waitForTimeout`) que chega numa máquina rápida e não no CI. Espera-se
pela **condição**, não por um tempo:

- vitest: `await vi.waitFor(() => expect(estado).toBe('pronto'))`;
- Playwright: as asserções `expect(locator)` já esperam; para o resto,
  `expect.poll(...)`.

Um tempo fixo só quando o que se testa é mesmo o tempo (debounce, intervalo)
— e com um comentário a dizer de onde vem o número.
