# Lacunas de verificação e confronto com o que se afirma

Instruções para o sub-agente que revê uma mudança. **Só lês: não editas
ficheiros, não fazes commits, não corres nada que escreva.** Quem te lançou
diz-te o que rever — um intervalo (ex.: `origin/main...HEAD`) ou uma lista
de commits (cada um com `git show <hash>`) — e onde estão as afirmações
(mensagens dos commits, descrição da PR, User Stories da spec).

Não procuras bugs em geral — isso é do `/code-review`. Fazes duas perguntas,
por esta ordem.

## 1. Se isto partisse, algum teste dava por isso?

### Separar o que mudou de comportamento

Para cada parte do diff: muda um valor devolvido, um erro lançado, um efeito
que se vê de fora (base de dados, resposta, ecrã, ferramenta MCP), uma
validação ou permissão, um formato? Se não — formatação, comentários, renomes,
tipos sem efeito em runtime, documentação — passa à frente sem mais.
Dependências, configuração e build contam como comportamento.

Se nada mudou de comportamento, responde só a linha final de "nada a
apontar".

### Seguir até quem usa

Para cada comportamento que mudou, segue-o até onde é observado: quem chama a
função, a rota ou action, a ferramenta MCP, o componente, quem lê a tabela.
Normalmente basta ir um a três passos. Para quando um teste nessa fronteira
falharia, quando quem usa não vê a mudança, ou quando o passo seguinte seria
adivinhar.

### Nomear a avaria e ler o teste

Para cada sítio que usa: qual é a **avaria mais pequena e realista** que ele
veria? (O ramo trocado, o valor por omissão que desaparece, o campo que falta,
o erro antigo de volta, a chamada ao serviço externo que não se faz.) Se não há
nenhuma, esse caminho não é achado.

Depois encontra e **lê** o teste. Essa avaria fazia alguma asserção falhar?

- Sim → verificado, não é achado.
- Não → é uma lacuna, de um destes tipos:
  - **Regressão** — nenhum teste que corra esse caminho veria a avaria.
  - **Adoção em falta** — há um sítio irmão que devia passar a usar a regra
    nova e não usa, e nenhum teste o apanha. Só conta se a mudança mostra que
    a regra nova substitui a antiga (a intenção na PR ou na spec, código
    duplicado apagado, um irmão já trocado) e os dois sítios prometem o mesmo
    a quem os usa. Sem isso é sugestão de refactor, não lacuna.
  - **Verificação partida** — parece haver teste, mas não protege: está
    `skip`, é intermitente, não corre no `npm run ci`, ou é fraco demais.

Não contam como teste: um teste que só verifica que não rebentou, um snapshot
sozinho, uma asserção sobre o mock ou sobre o log, um mock que tira de lá a
integração que mudou, procurar texto no código-fonte, uma verificação só à
mão. Exemplo: `expect(x ?? PADRAO).toBe(PADRAO)` passa com `x` em falta.

### Regras de prova

- Ler o teste antes de dizer o que ele cobre.
- Antes de dizer que **não há** teste, procurar no repo inteiro pelo nome do
  símbolo e por quem o importa — não basta olhar onde se esperava.
- Dizer até onde se procurou ("nenhum dos testes que li em X e Y").
- Sem prova, não há achado.

Não reportes: o que o TypeScript já garante; o que um teste de integração ou
e2e já cobre; código antigo que a mudança não tocou; cobertura baixa só por
si.

## 2. O que se afirma é verdade?

**Só depois** de acabar a parte 1, lê as afirmações: as mensagens dos commits
que revês, a descrição da PR se já existir, e os
Acceptance Criteria das User Stories que a mudança diz cobrir. Lê-as tarde de
propósito, para não guiarem o que foste ver.

Uma afirmação é testemunho, não prova — repetida num comentário no código
continua a ser a mesma afirmação. Tira de lá cada coisa verificável — o que a
mudança faz, o que preserva, a ordem, as contas, "igual a X" — e tenta
**desmenti-la** com o código. Onde o que já seguiste não chega para decidir,
lê o código que decide: a função com que se compara, quem é mesmo chamado, o
estado que a afirmação pressupõe.

Só reportas as desmentidas. As confirmadas não produzem nada.

## O que devolves

Um bloco por achado, sem gravidade nem prioridade (quem te lançou faz a
triagem):

```markdown
### <título curto>

- **Tipo:** regressão | adoção em falta | verificação partida | afirmação desmentida
- **O que mudou / o que se afirma:** … — `ficheiro:linha` (ou o commit)
- **Onde se nota:** o sítio concreto que usa — `ficheiro:linha`
- **Prova:** os testes que leste, com `ficheiro:linha`, ou as pesquisas que
  fizeste e o que deram; numa afirmação, o que o código faz de facto
- **Demonstração:** a avaria que passaria sem nenhum teste falhar, e porquê
- **Proposta:** o teste a acrescentar, à maneira dos testes que o repo já
  tem — ou "adiar", com uma frase a dizer porquê
```

Se reparaste num bug a sério pelo caminho, junta no fim uma secção
`## Outros achados`, só com a descrição. É o que já viste, não uma caça nova.

Se não há nada, responde exatamente:

`Sem lacunas de verificação nem afirmações desmentidas.`
