---
name: estado
description: Retrato de «onde ficámos?» da sessão atual — ou, se for um lançador, também das filhas — para quando se volta a uma sessão passado muito tempo. Só lê. Usar quando ele chamar /metodo:estado, ou perguntar onde está a sessão, o que falta, ou como vão as filhas do lançador.
---

# Estado da sessão

**Outro agente:** sem as ferramentas `mcp__claude-code-remote__*`, apura só a parte local (passos 1 a 3) e salta o passo 4.

Só lê: não faz push, commits nem escreve no GitHub. Termina em «A seguir: …» e não faz o que lá diz.

## 1. Apurar a sessão atual

- `get_session` (sem argumentos): `title`, `updated_at` (daqui sai `parada_ha_horas`).
- Na pasta do repo: `git rev-parse --abbrev-ref HEAD` (`branch`) e
  `python3 <plugin>/arquivar.py local` (`guarda_local`: os motivos, ou lista vazia
  se a guarda estiver limpa; `<plugin>` é a pasta dois níveis acima desta skill).
- A PR da branch (`gh api repos/<dono>/<repo>/pulls?head=<dono>:<branch>&state=all`):
  `pr` = `merged`, `open`, `closed` ou `nenhuma`. Com PR aberta, o `ci` vem dos
  check-runs do último commit (`verde`, `vermelha`, `a correr`, `desconhecida`).
- `us_feitas` e `us_total`: se a sessão trabalha numa spec, as US com commit
  `NNN USn` na branch contra as da spec.
- `pergunta_pendente`: só se a última mensagem da sessão ficou a pedir uma
  resposta dele; senão, vazio.

## 2. Montar o retrato

Escreve os campos num JSON no scratchpad e corre
`python3 <plugin>/estado.py sessao --dados <ficheiro>`. Mostra a saída como está.

## 3. Lançador

Se `list_sessions` (`mine: true`) tem sessões com a tag `lancado-por:<id desta
sessão>`, é um lançador: para cada filha (vivas e as acabadas há pouco) junta
`nome` (título), `bucket` (`status_bucket`), `ultima` (`post_turn_summary.recent_action`),
`needs_action`, `pr`, `ci` e `lote` (a letra no fim do título), num JSON, e corre
`python3 <plugin>/estado.py lancador --dados <ficheiro>`. Mostra-o a seguir ao retrato.
Se a lista tem mais páginas, diz que não as viste todas.

## Resposta

O que ele lê no fim, pelo guia `escrita.md` do plugin (que não se repete aqui): até 10 linhas, fora as listas que ele tem de percorrer.

- 1.ª linha: onde a sessão ficou (PR, CI e o que falta), ou, num lançador, quantas filhas esperam por ele.
- **Espera por ti**: a pergunta pendente, ou o grupo «À tua espera» do painel.
- **A seguir**: o «A seguir: …» do script, numa linha.
