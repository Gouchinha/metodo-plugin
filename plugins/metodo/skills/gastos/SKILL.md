---
name: gastos
description: Relatório de gastos do Claude Code — últimos 7 e 30 dias por repo, modelo, sub-agentes, skill e tamanho do contexto, as sessões mais caras e dicas tiradas dos números. Usar quando ele pedir os gastos, o consumo, quanto do plano está a usar, onde gasta mais, ou chamar /metodo:gastos.
---

# Gastos

## 1. Correr

O script está no plugin, em `hooks/gastos.py` (a partir da pasta desta skill:
`../../hooks/gastos.py`):

```bash
python3 <plugin>/hooks/gastos.py relatorio
```

Lê os registos de todas as sessões neste servidor (`~/.claude/projects`,
com os sub-agentes) e demora uns segundos. Só escreve a calibração
(`~/.claude/metodo-gastos/calibracao.json`), com os limites batidos que
encontrar.

### Calibrar (`/metodo:gastos calibrar …`)

A % do plano é uma estimativa: o script calcula quanto cabe em cada limite a
partir das vezes em que ele lhe bateu (cada uma conta como 100%) e dos
valores que ele der. Quando ele chamar `/metodo:gastos calibrar` com os
números do `/usage`, passam-se tal e qual:

```bash
python3 <plugin>/hooks/gastos.py calibrar 5h 40% semana 22% reset ter 9h
```

Aceita um limite sozinho. O `reset` é o dia e a hora em que o `/usage` diz que
a semana recomeça, na hora de Lisboa. Basta dá-lo uma vez, mas **na primeira
calibração da semana pede-se sempre**: sem ele, o script conta os últimos 7
dias, e a % que o `/usage` mostra a meio da semana só cobre os dias desde o
reset, o que dá uma capacidade semanal várias vezes maior. Se ele chamar sem
números, pede-lhe que abra o `/usage` e diga as duas % e o reset.

## 2. Mostrar

Ele lê no telemóvel: o relatório do script é a base, mas a resposta é curta.

1. **A janela de 5h atual e os dois totais** (7 e 30 dias) em % do plano, com
   o $ entre parênteses como o script os dá, e a sessão típica — numa linha
   cada. A % vem primeiro; o $ é só referência.
2. **Onde pesou** — os três maiores fatores dos 7 dias, com a percentagem.
   Se os 7 dias diferem muito dos 30 (um repo, um modelo ou os sub-agentes a
   subir), dizê-lo. Se a linha **Hooks** do relatório passar de 2% em alguma
   janela, entra aqui, com o tipo que mais pesa.
3. **As sessões mais caras** dos 7 dias, pelo nome.
4. **Dicas** — 2 a 4, tiradas destes números, não genéricas (abaixo).
5. A linha **Calibrado** do fim do relatório, resumida: com quantos pontos
   está cada limite. Se algum estiver sem pontos (a % fica `—`), sugerir
   `/metodo:gastos calibrar` com os valores do `/usage`.

## Resposta

O que ele lê no fim, pelo guia `escrita.md` do plugin (que não se repete aqui): até 10 linhas, fora as listas que ele tem de percorrer.

- 1.ª linha: o resultado (a janela de 5h em % do plano, com os totais de 7 e 30 dias).
- **Espera por ti**: calibrar com o `/usage`, só se algum limite estiver sem pontos.
- **A seguir**: a dica que mais poupa, numa linha. «2. Mostrar» diz o que entra em cada linha.

## Dicas: o que cada número quer dizer

- **Contexto acima de 500 mil é mais de metade do custo** → sessões a mais
  longas do que a tarefa: passagem para sessão nova (uma issue `vez:minha`, ou o EM-CURSO) ou `/compact`
  quando o aviso sair.
- **Leitura de cache domina (> 60%)** → é a conversa a ser relida a cada
  mensagem — o remédio é o mesmo: conversas mais curtas.
- **Sub-agentes acima de ~30%** → lançamentos em massa (um por repo, um por
  ideia) pesam de uma vez; só quando compensa, `Explore` ou Haiku para ler.
- **Escrita de cache alta (> 30%)** → outputs grandes a entrar na conversa
  (logs, ficheiros inteiros, `npm run ci` completo): cortar com `tail`, `-q`.
- **Um modelo caro (Fable, Opus antigo) com peso alto** → o Opus 5.5 relê a
  conversa a 0,20 $/M contra 0,50 $ do Opus 5; o Fable só para o mais difícil.
- **Uma sessão sozinha acima de ~15% do período** → ver o que foi: se é uma
  sessão de vários dias, é o caso típico de "uma tarefa, uma sessão".
- **Voltas de hook acima de ~3%** (linha **Hooks**: voltas que o modelo só deu
  por causa de um hook — mudar o título, repetir uma chamada negada, continuar
  depois de um Stop que bloqueou) → ver a spec 004 do claude-kit, onde estão
  os cortes por decidir.
- **A raiz `~/repos` com peso alto** → trabalho que atravessa repos carrega mais
  contexto; o que é de um repo só, numa sessão nesse repo.

Se o script disser que há modelos **sem preço na tabela**, avisar: esses
gastos ficaram de fora, e o preço entra no `PRECOS` do `gastos.py` (numa PR
ao claude-kit).
