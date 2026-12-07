#!/usr/bin/env python3
"""Monta o prompt de uma sessão lançada pelo `/metodo:lancador` e as linhas `Closes`/`Refs` da PR do lote.

    lancar.py prompt --tipo ideia|spec|bug|pendente --repo <dono/repo>
                     --item "<texto do item>" [--issue N] --nome "<nome da sessão>"
                     --modo seguido|ciclo --merge dele|automatico --ronda nao|sim
                     --ambiente nuvem|servidor
                     [--lote A --lancador <session_id> [--branch-lote <branch>]] [--paralelas "<itens>"]
                     [--spec <caminho> --us "US1–US3"] [--migracao N]
                     [--conflito "<ponto em comum e o que fazer>" ...] [--preview]
                     [--espera-entrou "a 030 entrou na main com a PR #120"]
                     [--branch <prefixo>/<tipo>/<resumo>]

    lancar.py prompt --tipo despachar --pendentes "163,153,144" [--item "<citação>"]
                     --repo … --nome … --modo … --merge … --ronda … --ambiente …

    lancar.py fecha --dados <ficheiro.json|->

    lancar.py ordem --dados <ficheiro.json|->

    lancar.py dele --dados <ficheiro.json|-> --ambiente nuvem|servidor [--item-despachar N]

    lancar.py muda-lote (--lote B [--branch-lote <branch>] | --sem-lote --merge dele|automatico)
                        --lancador <session_id>

    lancar.py estimativa --tipo pendente|ideia|bug|spec|despachar [--us <n>]
                         [--modo ciclo|seguido] --modelo opus|sonnet|haiku

Imprime o prompt completo. O lançador decide o quê e por que ordem; o que é
mecânico (a abertura pela citação e pelo nome, a linha das escolhas, a reserva,
a verificação, a entrega ao lote, o que a sessão nunca faz) sai daqui, sempre
igual. Não cria sessões: isso continua a ser a ferramenta `create_session`.

`--tipo despachar` (spec 061 US3) monta a sessão «Despachar os teus pendentes»: percorre com ele as issues
de `--pendentes` (inteiros positivos separados por vírgula, com espaços e `#` opcionais), pela ordem dada, lê
cada uma, pergunta-lhe o que fazer (spec 025) e fecha, comenta ou passa a `vez:minha` conforme a resposta.
Não escreve código nem abre PR, por isso não leva reserva, verificação nem entrega, nem entra em lote. O
item é a lista: `--item` é opcional (sem ele a citação é `Despachar os teus pendentes: #163, #153, #144`).
Recusa (código 2) sem `--pendentes` ou vazio, um valor que não é inteiro positivo, `--issue`, `--lote` ou
`--lancador`, e `--pendentes` com outro tipo. O resto da validação (modo, merge, ronda, ambiente, repo,
nome) vale como nos outros tipos. `estimativa --tipo despachar` é de tamanho pequeno (`custo baixo · tempo curto`,
com um degrau a mais de custo em Opus).

`fecha` (spec 047) imprime as linhas `Closes`/`Refs` da PR de um lote, uma por linha. O
JSON é {"<issue>": {"sub_issues": <a saída de gh api repos/<dono>/<repo>/issues/<N>/sub_issues>,
"feitas": [<sub-issues que o lote faz>]}}; `sub_issues` é obrigatória (`[]` num bug ou pendente
sem sub-issues), `feitas` é opcional. Para ter a lista toda, mesmo com mais de 100:
`gh api --paginate --slurp 'repos/<dono>/<repo>/issues/<N>/sub_issues?per_page=100' | jq add`. Por issue: `Closes #<us>` por cada sub-issue feita; depois
`Closes #<issue>` se nenhuma sub-issue aberta fica por fazer (também sem sub-issues), senão
`Refs #<issue> — fica aberta: #a, #b por fazer`. Sub-issue fechada não conta; uma «feita» que não
é sub-issue da issue é recusada.

`ordem` (spec 061) imprime os `id` da lista do lançador, um por linha, pela ordem em que se propõem.
O JSON é `[{"id": <texto ou número>, "grupo": "spec"|"minha"|"bug"|"ideia", "criado": "<ISO 8601>",
"depende": [ids]}]` (`depende` é opcional). Um item nunca vem antes daquele de que depende; uma
dependência que não está na lista ignora-se (fica para o passo 6 do lançador). Entre os prontos,
escolhe-se o de menor (grupo, criado, id), com as specs primeiro, depois `minha` e `bug` juntos, depois
as ideias. Recusa (código 2) um ciclo (diz os ids), um grupo desconhecido, um id repetido, um item sem
`id` ou `criado` e uma entrada que não seja uma lista.

`dele` (spec 061) imprime o bloco «Os teus pendentes (N)» que fica por baixo da lista do lançador: as
issues abertas que são a vez dele. O JSON é `[{"number", "title", "created_at", "labels", "depende": [n]}]`
(`labels` como o GitHub as dá, objetos com `name`, ou só os nomes; `depende` é opcional). Um grupo por vez,
por esta ordem: `vez:tua` («É a tua vez»), `vez:app`, `vez:terreno` (só se fecham depois de ele testar) e,
só com `--ambiente nuvem`, `vez:servidor` («não dá daqui»; no servidor já são itens da lista). Uma issue com
várias destas labels vai para o primeiro grupo; sem nenhuma, ignora-se. Cada issue é uma linha
`- #163 — título` (nunca no formato `N. «nome» — …` da lista, que o hook `guarda-sim-a-lista.py` reconhece);
dentro do grupo, as dependências primeiro e depois a mais antiga (usa `ordenar`). Com `--item-despachar N`
(o número do item «Despachar pendentes» na lista) e issues fora de `vez:servidor`, a última linha propõe
lançá-lo. Sem issues a mostrar não imprime nada. Recusa (código 2) uma entrada que não é lista, uma issue sem
`number`, `title` ou `created_at`, um ciclo nas dependências e um `--ambiente` que falte ou não valha.

`muda-lote` (spec 055) imprime a mensagem que o lançador manda por `send_message` a uma sessão já
lançada que muda de lote. Com `--lote B` a primeira linha é `Passas ao **lote B**.` (a entrega passa
a ser a do lote: um push, sem PR, sem tocar na versão, resumo ao lançador; `--branch-lote` diz onde
ele junta; quem vinha de fora de lote fecha a PR sem fundir e desfaz o commit da versão); com
`--sem-lote` é `Sais do lote.` (a sessão abre ela a PR, sobe a versão e fica com a frase do merge de
`--merge dele|automatico`, obrigatório aqui e recusado com `--lote`). O hook
`estado-da-sessao.py` lê essa primeira linha para mudar a letra no título da sessão. `--lote` e
`--sem-lote` excluem-se e um é obrigatório; `--lancador` é obrigatório; `--branch-lote` só com `--lote`.

`estimativa` imprime numa linha a escala grosseira de um item da lista
(`custo médio · tempo curto`, sem números; spec 050): o tamanho de base sai do
tipo (pendente, despachar e ideia em ciclo, pequeno; bug e ideia em seguido, médio; spec
pelas US que faltam: 1–2 pequeno, 3–4 médio, 5 ou mais grande); o tempo é o
tamanho, o custo é o tamanho com um degrau acima em Opus. Aceita nomes
completos de modelo (`claude-opus-5-5`). Falha se a spec não traz `--us` (>= 1). `--us` só conta na spec e `--modo` só
na ideia (nos outros tipos são ignorados). A ideia sem `--modo` (a lista sai antes de ele o escolher) imprime
o intervalo entre ciclo e seguido: `custo baixo a médio · tempo curto a médio`
(com opus, `custo médio a alto`). O modelo reconhece-se pelo token inteiro:
`opus`, `sonnet`, `haiku` ou `claude-<modelo>[-...]`.

Falha (código 2, mensagem em português no stderr) quando falta a linha das
escolhas, quando `--lote` vem sem `--lancador` (ou ao contrário), quando uma
spec não diz o caminho e as US, quando o nome não cumpre a spec 041, quando
`--branch` não tem a forma `<prefixo>/<tipo>/<resumo>` (a do `branch.py nome`, spec 049), ou (no
`fecha`) com JSON inválido ou uma «feita» que não é sub-issue.

Só biblioteca padrão. Testes: scripts/testar_lancar.py.
"""
import argparse
import heapq
import importlib.util
import os
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone

TIPOS = ("ideia", "spec", "bug", "pendente", "despachar")
MODOS = ("seguido", "ciclo")
MERGES = {"dele": "dele", "teu": "dele", "automatico": "automático", "automático": "automático"}
RONDAS = {"nao": "não", "não": "não", "sim": "sim"}
AMBIENTES = ("nuvem", "servidor")
GRUPOS_ORDEM = {"spec": 0, "minha": 1, "bug": 1, "ideia": 2}
# Spec 061 US2: os grupos do bloco «Os teus pendentes», pela ordem em que saem (label, título).
GRUPOS_DELE = (
    ("vez:tua", "É a tua vez"),
    ("vez:app", "À espera de uma versão da app"),
    ("vez:terreno", "Por testar no terreno — só se fecham depois de testares"),
    ("vez:servidor", "Passos de servidor — não dá daqui: só num lançador no servidor"),
)


class Erro(Exception):
    """Uma recusa com mensagem para quem chamou (código de saída 2)."""


def validar_branch(nome):
    """Valida com o `branch.py` (na mesma pasta); a recusa dele passa a ser a nossa."""
    caminho = os.path.join(os.path.dirname(os.path.abspath(__file__)), "branch.py")
    spec = importlib.util.spec_from_file_location("metodo_branch", caminho)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    try:
        modulo.validar_branch(nome)
    except modulo.Erro as e:
        raise Erro(f"--branch: {e}")


def validar_nome(nome):
    if not nome or not nome.strip():
        raise Erro("falta --nome: o nome da sessão (spec 041)")
    if len(nome) > 30:
        raise Erro(f"o nome «{nome}» tem {len(nome)} caracteres; o máximo são 30 (spec 041)")
    if "«" in nome or "»" in nome:
        raise Erro("o nome não leva « nem » (spec 041): põem-se na linha do prompt, não no nome")
    if any(unicodedata.category(c) == "So" for c in nome):
        raise Erro("o nome não leva emoji (spec 041): o estado é posto à frente pelo hook")


def numeros_pendentes(texto):
    """Os números de `--pendentes` pela ordem dada (spec 061 US3); levanta Erro se algum não é inteiro positivo."""
    if texto is None:
        raise Erro('falta --pendentes "163,153,…": o tipo despachar percorre estas issues, pela ordem dada')
    partes = [p.strip() for p in texto.split(",")]
    partes = [p for p in partes if p]
    if not partes:
        raise Erro('--pendentes está vazio: diz as issues, por exemplo --pendentes "163,153"')
    numeros = []
    for p in partes:
        bruto = p[1:].strip() if p.startswith("#") else p
        if not re.fullmatch(r"[0-9]+", bruto) or int(bruto) < 1:
            raise Erro(f"--pendentes: «{p}» não é um número de issue (inteiro positivo)")
        if int(bruto) in numeros:
            raise Erro(f"--pendentes: o número {int(bruto)} repete-se; cada issue entra uma só vez")
        numeros.append(int(bruto))
    return numeros


def validar_despachar(a):
    numeros_pendentes(a.pendentes)
    if a.issue is not None:
        raise Erro("--issue com --tipo despachar: o item é a lista de --pendentes, não uma issue")
    if a.lote or a.lancador or a.branch_lote:
        raise Erro("--lote/--lancador com --tipo despachar: esta sessão não escreve código e não entra num lote")
    que_nao_usa = (
        ("--spec", a.spec), ("--us", a.us), ("--preview", a.preview), ("--branch", a.branch),
        ("--migracao", a.migracao), ("--conflito", a.conflito), ("--paralelas", a.paralelas),
        ("--espera-entrou", a.espera_entrou),
    )
    for opcao, valor in que_nao_usa:
        if valor:
            raise Erro(f"{opcao} com --tipo despachar: esta sessão só lê e comenta issues, não usa esta opção")


def validar(a):
    """Devolve os valores normalizados, ou levanta Erro."""
    em_falta = [f"--{k}" for k in ("modo", "merge", "ronda") if getattr(a, k) is None]
    if em_falta:
        raise Erro(
            f"falta a linha das escolhas ({', '.join(em_falta)}): o lançador di-las a todas as sessões "
            "e as sessões lançadas nunca as perguntam"
        )
    if a.modo not in MODOS:
        raise Erro(f"--modo «{a.modo}» não vale. Opções: {' | '.join(MODOS)}")
    if a.merge not in MERGES:
        raise Erro(f"--merge «{a.merge}» não vale. Opções: dele (ou teu) | automatico")
    if a.ronda not in RONDAS:
        raise Erro(f"--ronda «{a.ronda}» não vale. Opções: nao | sim (as sessões lançadas não perguntam a ronda)")
    if a.ambiente is None:
        raise Erro("falta --ambiente nuvem|servidor")
    if a.ambiente not in AMBIENTES:
        raise Erro(f"--ambiente «{a.ambiente}» não vale. Opções: {' | '.join(AMBIENTES)}")
    if not a.repo or not re.fullmatch(r"[\w.-]+/[\w.-]+", a.repo):
        raise Erro("--repo quer <dono>/<repo>")
    if a.tipo == "despachar":
        validar_despachar(a)
    elif a.pendentes is not None:
        raise Erro("--pendentes só vale com --tipo despachar")
    if a.tipo != "despachar" and (not a.item or not a.item.strip()):
        raise Erro("falta --item: o texto do item, tal como está escrito (a sessão abre por ele, em citação)")
    validar_nome(a.nome)
    if a.numero_spec is not None:
        raise Erro(
            "--numero-spec já não existe: o lançador deixou de reservar números de spec (spec 047). "
            "A sessão escolhe o número quando escreve a spec, e o lançador renumera as colisões ao juntar. "
            "As migrações continuam reservadas (--migracao)."
        )
    if a.lote and not a.lancador:
        raise Erro("--lote sem --lancador: a sessão de um lote manda o resumo ao lançador, por isso precisa do id dele")
    if a.lancador and not a.lote:
        raise Erro("--lancador sem --lote: o id do lançador só serve a uma sessão de lote")
    if a.branch_lote and not a.lote:
        raise Erro("--branch-lote sem --lote: a branch onde o lançador junta só serve a uma sessão de lote")
    if a.tipo == "spec" and not (a.spec and a.us):
        raise Erro("uma spec por implementar leva --spec <caminho> e --us «US1–US3» (as que faltam)")
    if a.branch is not None:
        validar_branch(a.branch)
    return MERGES[a.merge], RONDAS[a.ronda]


def citacao(a):
    if a.tipo == "despachar" and not (a.item and a.item.strip()):
        texto = "Despachar os teus pendentes: " + ", ".join(f"#{n}" for n in numeros_pendentes(a.pendentes))
    else:
        texto = a.item.strip()
    if a.issue and not texto.startswith(f"#{a.issue}"):
        texto = f"#{a.issue} · {texto}"
    return "\n".join(f"> {linha}" if linha else ">" for linha in texto.splitlines())


def abertura(a):
    return f"""## A abertura (antes de tudo)

A primeira coisa que fazes é responder, **antes de qualquer chamada a ferramentas** (sem `Read`, `Bash`, `Skill` nem `AskUserQuestion` primeiro), com duas linhas, por esta ordem: 1.º o item, em citação, exatamente como está abaixo; 2.º, sozinha numa linha e exatamente neste formato, o nome da sessão. É por esta linha que a sessão fica com o nome (spec 041), e é por ela que ele reconhece o item logo. Só depois vem o resto. Uma primeira resposta que abra com uma ferramenta, ou com «Vou começar por…», está errada. A tua primeira resposta começa assim:

{citacao(a)}
Nome da sessão: «{a.nome}»"""


def escolhas(a, merge, ronda):
    return f"""## O que ele já decidiu (para este lançamento inteiro)

Modo: {a.modo} · Merge: {merge} · Ronda: {ronda}

Foi ele que o escolheu, uma vez, no lançador. **Não perguntes o modo, o merge nem a ronda**, nem os repitas a ele: valem para esta sessão como o nível «sessão» da escolha (spec 038). Às chamadas do `escolhas.py` que leem valores juntas `--sessao modo={a.modo} --sessao merge={"automatico" if merge == "automático" else "dele"} --sessao ronda={"nao" if ronda == "não" else "sim"}`. Se ele o mudar a meio, vale a última palavra dele."""


def por_onde_comecar(a):
    if a.tipo == "despachar":
        ordem = ", ".join(f"#{n}" for n in numeros_pendentes(a.pendentes))
        return (
            f"Percorres com ele os pendentes dele, um a um, pela ordem dada ({ordem}). Para cada um:\n"
            "1. Lês o corpo e os comentários da issue (`gh api` REST ou o MCP do GitHub); as respostas dele e as tuas "
            "estão nos comentários.\n"
            "2. Dizes numa linha o que ela espera dele.\n"
            "3. Perguntas como manda a spec 025: a pergunta e as opções escritas no chat, numeradas, uma linha por "
            "opção, e logo o seletor com as mesmas. As opções são as que se aplicam: **feito** (fechar), **responder** "
            "(o texto dele), **adiar** (fica como está), **passar ao Claude** (`vez:minha`). Podes agrupar até quatro "
            "issues numa só chamada do seletor.\n\n"
            "Aplicas a resposta assim:\n"
            "- Comentas na issue com a resposta dele, **sempre** com o rodapé do Claude no fim: uma linha `---` e a "
            "linha `_Generated by [Claude Code](https://claude.ai/code)_`. Sem rodapé, o workflow `pendentes` toma o "
            "teu comentário por uma resposta dele e muda a vez por engano.\n"
            "- Feito ou testado: fechas a issue como `completed`.\n"
            "- A resposta pede trabalho do Claude: tiras a label de vez que lá estava e pões `vez:minha`.\n"
            "- Adiado: nada muda, nem comentário.\n"
            "- Numa `vez:terreno` que ele diz que falhou: comentas o que falhou e passas a `vez:minha`.\n"
            "- Numa `vez:app`: só fechas se ele disser que a versão saiu e está bem."
        )
    if a.tipo == "ideia":
        if a.modo == "seguido":
            corpo = (
                "Começa por `/metodo:ideia`. O modo é `seguido`: depois da spec, vais ao código e à PR nesta sessão "
                "(secção «Modo seguido» da skill), **mas só se ele respondeu às perguntas sobre a ideia**. Se avançaste "
                "com opções recomendadas sem resposta dele (decisões provisórias; acontece quando ele não está), "
                "**para na spec**: entrega a spec, lista «Decisões provisórias, a rever por ti» e diz que implementas "
                "quando ele as confirmar."
            )
        else:
            corpo = (
                "Começa por `/metodo:ideia`. O modo é `ciclo`: a spec é o produto, e **paras nela**; o código é outra "
                "conversa. Não ofereças o seguido nem perguntes o merge."
            )
        corpo += f" A ronda está decidida (`{RONDAS[a.ronda]}`): escreve `**Ronda:** {RONDAS[a.ronda]}.` na spec sem perguntar."
        corpo += (
            " O número da spec escolhes tu, só quando a escreveres (spec 047): o próximo livre acima do maior em "
            "`origin/main` e nas branches remotas (`git ls-tree --name-only origin/<branch> docs/features/`); se "
            "ninguém escrever spec, não se gasta número. Num lote, se colidir com outra sessão, o lançador renumera ao juntar."
        )
        return corpo
    if a.tipo == "spec":
        return (
            f"Começa por `/metodo:us`. É uma spec por implementar: `{a.spec}`, as US que faltam são **{a.us}**. "
            "O `Modo` conta só para as ideias; aqui implementas."
        )
    if a.tipo == "bug":
        return (
            "Começa por `/metodo:depurar` (a causa antes da correção) e implementa o fix com `/metodo:us` (teste que "
            "reproduz o bug primeiro). O `Modo` conta só para as ideias; aqui corriges."
        )
    return "Começa por `/metodo:us`. É um pendente que é a vez do Claude; implementa-o. O `Modo` conta só para as ideias."


def onde_trabalha(a):
    if a.tipo == "despachar":
        corpo = (
            "Corres num contentor de nuvem, com um clone fresco do repo. Não mexes no código: não crias branch nem worktree. "
            "O `gh pr`, o `gh issue` e o `gh project` são recusados aqui: usa `gh api` (REST) ou o MCP do GitHub."
            if a.ambiente == "nuvem"
            else "Corres no servidor. Não mexes no código: não crias branch nem worktree. Lês e mudas as issues com o MCP do "
            "GitHub, `gh api` ou o `gh`."
        )
        return corpo
    if a.ambiente == "nuvem":
        corpo = (
            "Corres num contentor de nuvem, com um clone fresco do repo, numa branch tua. Não há previews no contentor "
            "nem o `~/.claude` do servidor. **O contentor é efémero: tudo vai em commit e push**, e nunca ficas com mais "
            "de uma US por empurrar (depois de cada US verificada, push). O CPU é só teu. Se o repo usa PostgreSQL e o "
            "`pg_lsclusters` o mostra `down` (o setup script só corre num contentor novo, não quando a sessão retoma), "
            "liga-o com `pg_ctlcluster <versão> <cluster> start`. Para ires buscar outro repo: `add_repo` e depois "
            "clonar como a ferramenta indicar, nunca `git clone` por URL simples (falha sem credenciais). "
            "O `gh pr`, o `gh issue` e o `gh project` são recusados aqui: usa `gh api` (REST) ou o MCP do GitHub."
        )
    else:
        corpo = (
            "Corres no servidor, num worktree teu, sem mexer na pasta principal: cria-o com `scripts/worktree.sh "
            "<repo> <branch>` do claude-kit, que te dá a porta e o `.env` próprios (spec 029)."
        )
    partes = [corpo]
    if a.paralelas:
        partes.append(f"Estão outras sessões a trabalhar neste repo ao mesmo tempo: {a.paralelas}. Não vos pisem.")
    for c in a.conflito or []:
        partes.append(f"Ponto em comum: {c}.")
    if a.migracao:
        partes.append(f"Se criares uma migração, o número é o **{a.migracao}**, reservado para ti.")
    if a.branch:
        partes.append(
            f"A tua branch é `{a.branch}` (spec 049). Se o HEAD está solto, `git checkout -b {a.branch}`; se estás noutra "
            f"branch que ainda não empurraste, guarda o nome dela (`git config branch.{a.branch}.metodo-original <nome>`) e "
            f"`git branch -m {a.branch}`. Se o primeiro push for recusado por causa do nome, volta ao nome original "
            f"(`git branch -m $(git config --get branch.{a.branch}.metodo-original)`), empurra e diz porquê no resumo (ou na PR)."
        )
    return " ".join(partes)


def reserva(a):
    if a.issue:
        if a.lote:
            entrega = (
                f"A PR do lote (aberta pelo lançador) leva `Closes #{a.issue}` só se o lote fizer tudo o que a issue pede, "
                f"e `Refs #{a.issue}` se ficarem US por fazer (spec 047); no resumo ao lançador dizes que US (sub-issues) "
                "ficaram feitas. Com `Closes` a issue fecha ao fundir, o que tira a reserva; com `Refs` fica aberta, e a "
                "`em-curso` tira-a o lançador ou a sessão."
            )
        else:
            entrega = (
                "A PR que o conclui leva `Closes #%d` (a da última US leva também o da spec), e fecha a issue ao fundir, "
                "o que tira a reserva." % a.issue
            )
        return (
            f"O item é a issue **#{a.issue}**. O lançador já lhe pôs a label `em-curso` (a reserva); se ela não estiver, "
            f"põe-na tu. Se abandonares o item, tira-a. {entrega} "
            "Não há `docs/EM-CURSO.md` nem `docs/ideias.md` para arrumar. "
            "Lê o corpo e os comentários da issue: as respostas dele vêm nos comentários (spec 045). "
            "Se é um passo `vez:servidor` e pede uma decisão dele, passa a issue a `vez:tua` com a pergunta, "
            "em vez de decidir."
        )
    return (
        "Este repo ainda está no regime dos ficheiros: quando o item ficar feito ou com spec, tira só a tua linha do "
        "`docs/ideias.md` ou do `docs/EM-CURSO.md`, no teu commit (numa spec por implementar a linha encolhe no commit "
        "de cada US e sai no da última). Como as outras sessões tiram linhas vizinhas do mesmo ficheiro, antes de dares "
        "a entrega por pronta faz rebase na `origin/main` e, num conflito nesses ficheiros, fica com as linhas que as "
        "outras já tiraram."
    )


def _numero(v, onde):
    if isinstance(v, bool) or not isinstance(v, int):
        raise Erro(f"{onde}: esperava um número inteiro, veio {v!r}")
    return v


def linhas_fecha(dados):
    """As linhas `Closes`/`Refs` da PR de um lote (spec 047), a partir das sub-issues.

    `dados`: {"<issue>": {"sub_issues": [{"number", "state"}...], "feitas": [<n>...]}}.
    Por issue (ordem numérica): `Closes #<us>` por cada sub-issue aberta que o lote faz; depois
    `Closes #<issue>` se nenhuma sub-issue aberta fica por fazer, senão `Refs #<issue> — fica
    aberta: …`. Uma sub-issue fechada não conta. Levanta Erro com estrutura errada ou com uma
    «feita» que não é sub-issue da issue.
    """
    if not isinstance(dados, dict):
        raise Erro("os dados têm de ser um objeto JSON {\"<issue>\": {\"sub_issues\": [...], \"feitas\": [...]}}")
    por_numero = {}
    for chave, valor in dados.items():
        if not isinstance(chave, str) or not re.fullmatch(r"[0-9]+", chave):
            raise Erro(f"a chave «{chave}» não é um número de issue")
        if not isinstance(valor, dict):
            raise Erro(f"issue #{chave}: esperava um objeto com `sub_issues` e `feitas`")
        por_numero[int(chave)] = valor
    linhas = []
    for issue in sorted(por_numero):
        valor = por_numero[issue]
        if "sub_issues" not in valor:
            raise Erro(
                f"issue #{issue}: falta `sub_issues` (para um bug ou pendente sem sub-issues, passa-se []); "
                "sem isso não sei se a issue tem US por fazer e não a fecho"
            )
        subs = valor["sub_issues"]
        feitas_brutas = valor.get("feitas") or []
        if not isinstance(subs, list) or not isinstance(feitas_brutas, list):
            raise Erro(f"issue #{issue}: `sub_issues` e `feitas` têm de ser listas")
        estado = {}
        for i, sub in enumerate(subs):
            if not isinstance(sub, dict):
                raise Erro(f"issue #{issue}: a sub-issue {i + 1} não é um objeto")
            numero = _numero(sub.get("number"), f"issue #{issue}, sub-issue {i + 1}, `number`")
            st = sub.get("state")
            if not isinstance(st, str) or st.lower() not in ("open", "closed"):
                raise Erro(f"issue #{issue}, sub-issue #{numero}: `state` tem de ser open ou closed, veio {st!r}")
            estado[numero] = st.lower()
        feitas = {_numero(n, f"issue #{issue}, `feitas`") for n in feitas_brutas}
        for n in sorted(feitas - set(estado)):
            raise Erro(f"issue #{issue}: #{n} está em `feitas` mas não é sub-issue dela; não fecho outra coisa por engano")
        abertas = {n for n, st in estado.items() if st == "open"}
        linhas += [f"Closes #{n}" for n in sorted(feitas & abertas)]
        por_fazer = sorted(abertas - feitas)
        if por_fazer:
            linhas.append(f"Refs #{issue} — fica aberta: {', '.join(f'#{n}' for n in por_fazer)} por fazer")
        else:
            linhas.append(f"Closes #{issue}")
    return list(dict.fromkeys(linhas))


def ler_dados(caminho):
    try:
        texto = sys.stdin.read() if caminho == "-" else open(caminho, encoding="utf-8").read()
    except OSError as e:
        raise Erro(f"não consegui ler {caminho}: {e.strerror or e}")
    try:
        return json.loads(texto)
    except json.JSONDecodeError as e:
        raise Erro(f"JSON inválido em {'stdin' if caminho == '-' else caminho}: {e}")


def _tem_de_ser_lista(valor, quem):
    """`depende` ausente (ou null) é lista vazia; qualquer coisa que não seja lista é recusada."""
    if valor is None:
        return []
    if not isinstance(valor, list):
        raise Erro(f"{quem}: `depende` tem de ser uma lista, não {valor!r}")
    return valor


def _quando(valor, id):
    try:
        d = datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
    except ValueError:
        raise Erro(f"«criado» inválido no item {id}: {valor!r} (esperava ISO 8601)")
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def ordenar(itens):
    """Spec 061: os `id` da lista pela ordem em que se propõem (Kahn com heap).

    Um item nunca vem antes de um de que depende (se esse estiver na lista); entre os
    prontos sai sempre o de menor (rank do grupo, criado, id; o id conta como número
    quando é só dígitos). Uma auto-dependência conta como ciclo.
    """
    if not isinstance(itens, list):
        raise Erro("a lista de itens tem de ser uma lista JSON")
    chaves, depende = {}, {}
    for item in itens:
        if not isinstance(item, dict) or "id" not in item:
            raise Erro(f"item sem «id»: {item!r}")
        id = str(item["id"])
        if id in chaves:
            raise Erro(f"id repetido: {id}")
        grupo = item.get("grupo")
        if grupo not in GRUPOS_ORDEM:
            raise Erro(f"grupo desconhecido no item {id}: {grupo!r} (as opções são {', '.join(GRUPOS_ORDEM)})")
        if "criado" not in item:
            raise Erro(f"item {id} sem «criado»")
        desempate = (0, int(id)) if re.fullmatch(r"[0-9]+", id) else (1, id)
        chaves[id] = (GRUPOS_ORDEM[grupo], _quando(item["criado"], id), desempate, id)
        depende[id] = _tem_de_ser_lista(item.get("depende"), f"item {id}")
    # `de` é o conjunto dos itens de que cada um depende e que estão na lista.
    de = {i: {str(d) for d in deps if str(d) in chaves} for i, deps in depende.items()}
    depois = {i: [] for i in chaves}
    for i, ds in de.items():
        for d in ds:
            depois[d].append(i)
    pendentes = {i: len(ds) for i, ds in de.items()}
    prontos = [chaves[i] for i, n in pendentes.items() if n == 0]
    heapq.heapify(prontos)
    saida = []
    while prontos:
        id = heapq.heappop(prontos)[3]
        saida.append(id)
        for outro in depois[id]:
            pendentes[outro] -= 1
            if pendentes[outro] == 0:
                heapq.heappush(prontos, chaves[outro])
    if len(saida) < len(chaves):
        # Os que ficaram são os do ciclo e os que dependem dele; tira os que nada mais espera.
        presos = {i for i in chaves if i not in set(saida)}
        while True:
            soltos = {i for i in presos if not any(o in presos and o != i for o in depois[i])
                      and i not in de[i]}
            if not soltos:
                break
            presos -= soltos
        nomes = sorted(presos, key=lambda i: chaves[i])
        raise Erro(f"itens bloqueados por um ciclo nas dependências: {', '.join(nomes)}")
    return saida


def _nomes_das_labels(labels, numero):
    if labels is None:
        return []
    if not isinstance(labels, list):
        raise Erro(f"issue #{numero}: `labels` tem de ser uma lista")
    nomes = []
    for l in labels:
        nome = l.get("name") if isinstance(l, dict) else l
        if not isinstance(nome, str):
            raise Erro(f"issue #{numero}: uma label não é um nome nem um objeto com `name`: {l!r}")
        nomes.append(nome)
    return nomes


def _numeros_de_depende(valor, numero):
    """`depende` de uma issue: cada entrada vira o número (int, «2» ou «#2»); outra coisa é recusada."""
    numeros = []
    for d in _tem_de_ser_lista(valor, f"issue #{numero}"):
        if isinstance(d, int) and not isinstance(d, bool):
            numeros.append(d)
            continue
        bruto = d.strip().lstrip("#").strip() if isinstance(d, str) else None
        if bruto is None or not re.fullmatch(r"[0-9]+", bruto):
            raise Erro(f"issue #{numero}: `depende` tem uma entrada que não é um número de issue: {d!r}")
        numeros.append(int(bruto))
    return numeros


def bloco_dele(issues, ambiente, item_despachar=None):
    """Spec 061 US2: o bloco «Os teus pendentes (N)» por baixo da lista do lançador ("" se não há nada)."""
    if ambiente not in AMBIENTES:
        raise Erro(f"--ambiente «{ambiente}» não vale. Opções: {' | '.join(AMBIENTES)}")
    if not isinstance(issues, list):
        raise Erro("as issues têm de ser uma lista JSON")
    vistas = [l for l, _ in GRUPOS_DELE if l != "vez:servidor" or ambiente == "nuvem"]
    grupos = {l: {} for l in vistas}
    for i in issues:
        if not isinstance(i, dict):
            raise Erro(f"issue que não é um objeto: {i!r}")
        numero = i.get("number")
        if isinstance(numero, bool) or not isinstance(numero, int):
            raise Erro(f"issue sem `number` inteiro: {i!r}")
        titulo = i.get("title")
        if not isinstance(titulo, str) or not titulo.strip():
            raise Erro(f"issue #{numero} sem `title`")
        nomes = _nomes_das_labels(i.get("labels"), numero)
        label = next((l for l, _ in GRUPOS_DELE if l in nomes), None)
        if label not in grupos:
            continue  # sem label de vez, ou vez:servidor no servidor
        if "created_at" not in i:
            raise Erro(f"issue #{numero} sem `created_at`")
        if any(numero in g for g in grupos.values()):
            raise Erro(f"issue repetida: #{numero}")
        grupos[label][numero] = i
    total = sum(len(g) for g in grupos.values())
    if not total:
        return ""
    partes = [f"Os teus pendentes ({total}):"]
    titulos = dict(GRUPOS_DELE)
    for label in vistas:
        g = grupos[label]
        if not g:
            continue
        itens = [
            {"id": n, "grupo": "minha", "criado": i["created_at"],
             "depende": [d for d in _numeros_de_depende(i.get("depende"), n) if d in g]}
            for n, i in g.items()
        ]
        linhas = [f"- #{n} — {g[int(n)]['title'].strip()}" for n in ordenar(itens)]
        partes.append("\n".join([f"{titulos[label]}:", *linhas]))
    if item_despachar is not None and any(grupos[l] for l in vistas if l != "vez:servidor"):
        partes.append(f"Para os despachar comigo, lança o {item_despachar} («Despachar pendentes»).")
    return "\n\n".join(partes) + "\n"


def verificacao(a):
    if a.ambiente == "servidor":
        return (
            "A verificação corre pela fila (`<plugin>/hooks/fila.sh <comando>`; o CPU é partilhado): o `verificar:local` do "
            "repo (lint, tipos e os testes do que mudou), e só depois do push. Um push por US, com os commits locais até lá. "
            "Sem o script `verificar:local`, vale `fila.sh npm run ci` (ou `scripts/verificar.sh`) e diz que o repo não tem o modo."
        )
    return (
        "O CPU é teu, mas o contentor nem sempre corre a suite do repo:\n"
        "- Se o `CLAUDE.md` (ou `AGENTS.md`) do repo tem a linha `Verificação na nuvem: <comando>`, é esse comando que "
        "corres, pela fila (`<plugin>/hooks/fila.sh <comando>`, que deixa o marcador que o hook do `git push` confere), "
        "depois de juntares a `origin/main` e antes do push.\n"
        "- Sem essa linha, ou se a suite completa não corre no contentor por causa do **ambiente** (base de dados, "
        "locale, binários) e não do código, **não a repitas em ciclo**: corre pela fila o lint, os tipos e os testes do "
        "que mexeste, faz o push, e a CI do GitHub é o árbitro. No máximo duas tentativas da suite completa. A "
        "descrição (ou o resumo para o lote) diz o que não correu localmente e porquê.\n"
        "- **Nunca mais de uma US por empurrar**: depois de cada US verificada, push."
    )


def onde_junta(lote, branch_lote):
    """A frase de onde o lançador junta o lote (vazia sem branch)."""
    if not branch_lote:
        return ""
    return f" O lançador junta o lote{lote} na branch `{branch_lote}`: tu não trabalhas nem fazes push nela, a tua branch é outra."


ENTREGA_SEM_LOTE = (
    "abres tu a PR no fim, sem ninguém to pedir, com o `/metodo:pr` inteiro. "
    "A versão sobe dentro da PR, como último commit (`chore: versão X.Y.Z`, `versao.py subir`, por cima da `main` "
    "atualizada), só num repo cujo workflow tem o job `tag` (`/metodo:release`); nunca crias tags nem fazes commits "
    "de versão na `main`."
)


def frase_merge(merge):
    """A frase do merge de uma entrega sem lote (`merge` já normalizado: «dele» ou «automático»)."""
    if merge == "automático":
        return "O merge é automático quando a CI passar (secção «Merge automático» do `/metodo:pr`)."
    return "O merge é dele: nunca ligues o merge automático nem `merge_pull_request`."


def entrega(a, merge):
    if a.lote:
        onde = onde_junta("", a.branch_lote)
        return (
            f"Fazes parte do **lote {a.lote}** (uma só PR e uma só CI para várias features do mesmo repo), e o lançador é a "
            f"sessão `{a.lancador}`. **Não abres PR.** Trabalhas numa branch tua a partir da `origin/main` e **não tocas na "
            "versão** (sobe o lançador, uma vez, ao juntar). Quando acabares: corre a revisão do `/metodo:pr` ao teu "
            "diff (`/code-review`, lacunas de verificação e, se aplicável, `/security-review`), faz **um só push** da branch "
            f"(sem PR) e manda ao lançador, por `send_message` para `{a.lancador}`, o resumo que será a tua secção da PR "
            "única: o que muda e que US cobre, os testes que entraram e o que correu localmente (e o que não correu, e "
            "porquê), os achados e o destino de cada um, «Depois do merge, testar» (e «Antes do merge, testar» num repo "
            "com previews) e, se as houver, as «Decisões provisórias, a rever por ti». Depois **ficas à espera**: o "
            "lançador pode devolver-te uma falha da CI do lote para corrigires, e não te arquivas antes de a PR do lote "
            "estar na `main`. Uma spec só de docs também entra no lote: o mesmo push e o mesmo resumo." + onde
        )
    base = f"Esta entrega é só tua (não há lote): {ENTREGA_SEM_LOTE} "
    base += frase_merge(merge) + " "
    if a.preview:
        base += (
            "É um item «com preview»: a PR leva a label `preview` e a descrição diz que o endereço aparece num comentário "
            "da PR em minutos. "
        )
    elif a.ambiente == "nuvem":
        base += "Sem preview: a descrição diz que o teste no preview fica por fazer, e que quem o faz é o `/metodo:fecho` ou ele. "
    return base.rstrip()


def fim(a):
    return (
        "Acabas com uma linha por issue a dizer o que lhe aconteceu (por exemplo `#163 — fechada: testado no terreno`, "
        "`#153 — passada a vez:minha: pede o fix do login`), e depois as que ficaram por despachar. Se ele não responder a "
        "alguma, fica como está. Não te arquivas sozinho."
    )


def nunca(a):
    itens = [
        "perguntar o modo, o merge ou a ronda (já estão decididos, acima);",
        "decidir por ele: uma pergunta a meio vai a ele, neste chat, escrita primeiro (spec 025) e só depois no seletor;",
        "lançar outras sessões (tu és uma sessão lançada);",
        "criar tags, fazer commits de versão na `main` ou fundir PRs;",
        "contornar um guarda (`--no-verify`, desligar um teste) para destrancar o trabalho;",
        "responder noutra língua: tudo em português de Portugal.",
    ]
    if a.tipo == "despachar":
        itens.insert(-1, "escrever código, fazer commits ou abrir PR (lês issues, perguntas e comentas);")
    return "## O que nunca fazes\n\n" + "\n".join(f"- {i}" for i in itens)


def montar(a):
    merge, ronda = validar(a)
    blocos = [
        f"És uma sessão lançada pelo `/metodo:lancador` para trabalhar no repo `{a.repo}`. Responde em português de Portugal.",
        abertura(a),
        escolhas(a, merge, ronda),
        "## Por onde começar\n\n" + por_onde_comecar(a),
        "## Onde trabalhas\n\n" + onde_trabalha(a),
    ]
    if a.tipo == "despachar":
        blocos += ["## O fim\n\n" + fim(a), nunca(a)]
        return "\n\n".join(blocos) + "\n"
    if a.espera_entrou:
        blocos.append("## A dependência já entrou\n\nO que este item esperava já está na `main`: " + a.espera_entrou.rstrip(".") + ".")
    blocos += [
        "## A reserva\n\n" + reserva(a),
        "## A verificação e o push\n\n" + verificacao(a),
        "## A entrega\n\n" + entrega(a, merge),
        nunca(a),
    ]
    return "\n\n".join(blocos) + "\n"


ESCALA_TEMPO = ("curto", "médio", "longo")
ESCALA_CUSTO = ("baixo", "médio", "alto")


def muda_lote(a):
    """A mensagem de `muda-lote` (spec 055 US4); a primeira linha é a que o hook lê."""
    if a.lote is not None and a.sem_lote:
        raise Erro("--lote e --sem-lote excluem-se: ou a sessão passa a um lote, ou sai dele")
    if a.lote is None and not a.sem_lote:
        raise Erro("falta --lote <letra> ou --sem-lote: diz para onde a sessão vai")
    if not a.lancador or not a.lancador.strip():
        raise Erro("falta --lancador <session_id>: a sessão manda-lhe o resumo, por isso precisa do id dele")
    if a.branch_lote and a.sem_lote:
        raise Erro("--branch-lote com --sem-lote: a branch onde o lançador junta só serve a quem fica num lote")
    if a.lote is not None and a.merge is not None:
        raise Erro("--merge com --lote: o merge só se diz a quem sai do lote (--sem-lote); no lote, é o lançador que funde")
    if a.sem_lote:
        if a.merge is None:
            raise Erro("falta --merge dele|automatico com --sem-lote: a sessão que abre a PR precisa de saber quem funde")
        if a.merge not in MERGES:
            raise Erro(f"--merge «{a.merge}» não vale. Opções: dele (ou teu) | automatico")
        return (
            "Sais do lote.\n\n"
            "Deixas de entregar ao lançador: " + ENTREGA_SEM_LOTE + " " + frase_merge(MERGES[a.merge]) + " "
            f"Quando a PR estiver aberta, avisa o lançador, por `send_message` para `{a.lancador}`.\n"
        )
    if not re.fullmatch(r"[A-Z]{1,2}", a.lote):
        raise Erro(f"--lote «{a.lote}» não vale: a letra do lote são uma ou duas maiúsculas A-Z")
    return (
        f"Passas ao **lote {a.lote}**.\n\n"
        "A entrega passa a ser a do lote: um só push da branch, sem PR, sem tocar na versão (sobe o lançador, uma vez, "
        f"ao juntar); se vinhas de fora de lote e já abriste a tua PR, fecha-a sem fundir, com um comentário a dizer "
        f"que passa ao lote {a.lote}; se já subiste a versão, desfaz esse commit (`git revert`). O resumo vai por "
        f"`send_message` para `{a.lancador}`, o lançador, que o junta na PR do lote {a.lote}."
        + onde_junta(f" {a.lote}", a.branch_lote)
        + f" Ficas à espera da PR do lote {a.lote} estar na `main` antes de te arquivares.\n"
    )


def modelo_de(nome):
    achado = re.fullmatch(r"(opus|sonnet|haiku)|claude-(opus|sonnet|haiku)(?:-.*)?", (nome or "").lower())
    if achado:
        return achado.group(1) or achado.group(2)
    raise Erro(f"--modelo «{nome}» não vale. Opções: opus | sonnet | haiku")


def estimativa(a):
    if a.tipo == "spec":
        if a.us is None or a.us < 1:
            raise Erro("a spec precisa de --us <n> com n >= 1: as US por fazer decidem o tamanho")
        grau = 0 if a.us <= 2 else 1 if a.us <= 4 else 2
    elif a.tipo == "ideia":
        if a.modo is None:
            return intervalo(0, 1, modelo_de(a.modelo) == "opus")
        grau = 0 if a.modo == "ciclo" else 1
    elif a.tipo == "bug":
        grau = 1
    else:  # pendente e despachar
        grau = 0
    custo = min(grau + (1 if modelo_de(a.modelo) == "opus" else 0), 2)
    return f"custo {ESCALA_CUSTO[custo]} · tempo {ESCALA_TEMPO[grau]}\n"


def intervalo(de, ate, opus):
    """A ideia sem modo escolhido: do ciclo ao seguido."""
    sobe = 1 if opus else 0
    c0, c1 = min(de + sobe, 2), min(ate + sobe, 2)
    return (
        f"custo {ESCALA_CUSTO[c0]} a {ESCALA_CUSTO[c1]} · "
        f"tempo {ESCALA_TEMPO[de]} a {ESCALA_TEMPO[ate]}\n"
    )


def parser():
    p = argparse.ArgumentParser(prog="lancar.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("prompt")
    s.add_argument("--tipo", choices=TIPOS, required=True)
    s.add_argument("--repo")
    s.add_argument("--item")
    s.add_argument("--issue", type=int)
    s.add_argument("--nome")
    s.add_argument("--modo")
    s.add_argument("--merge")
    s.add_argument("--ronda")
    s.add_argument("--ambiente")
    s.add_argument("--lote")
    s.add_argument("--lancador")
    s.add_argument("--branch-lote", dest="branch_lote")
    s.add_argument("--paralelas")
    s.add_argument("--spec")
    s.add_argument("--us")
    s.add_argument("--numero-spec", dest="numero_spec")
    s.add_argument("--migracao")
    s.add_argument("--conflito", action="append")
    s.add_argument("--preview", action="store_true")
    s.add_argument("--espera-entrou", dest="espera_entrou")
    s.add_argument("--branch")
    s.add_argument("--pendentes")
    f = sub.add_parser("fecha", help="as linhas Closes/Refs da PR de um lote (spec 047)")
    f.add_argument("--dados", required=True, help="ficheiro JSON (ou - para stdin)")
    o = sub.add_parser("ordem", help="a ordem da lista do lançador (spec 061)")
    o.add_argument("--dados", required=True, help="ficheiro JSON (ou - para stdin)")
    d = sub.add_parser("dele", help="os pendentes dele, por baixo da lista do lançador (spec 061)")
    d.add_argument("--dados", required=True, help="ficheiro JSON (ou - para stdin)")
    d.add_argument("--ambiente")
    d.add_argument("--item-despachar", dest="item_despachar", type=int)
    m = sub.add_parser("muda-lote", help="a mensagem de quem muda de lote ou sai dele (spec 055)")
    m.add_argument("--lote")
    m.add_argument("--sem-lote", dest="sem_lote", action="store_true")
    m.add_argument("--lancador")
    m.add_argument("--branch-lote", dest="branch_lote")
    m.add_argument("--merge")
    e = sub.add_parser("estimativa")
    e.add_argument("--tipo", choices=TIPOS, required=True)
    e.add_argument("--us", type=int)
    e.add_argument("--modo", choices=MODOS)
    e.add_argument("--modelo", required=True)
    return p


def main(argv):
    a = parser().parse_args(argv)
    try:
        if a.cmd == "fecha":
            sys.stdout.write("".join(l + "\n" for l in linhas_fecha(ler_dados(a.dados))))
        elif a.cmd == "ordem":
            sys.stdout.write("".join(i + "\n" for i in ordenar(ler_dados(a.dados))))
        elif a.cmd == "dele":
            if a.ambiente is None:
                raise Erro("falta --ambiente nuvem|servidor")
            sys.stdout.write(bloco_dele(ler_dados(a.dados), a.ambiente, a.item_despachar))
        elif a.cmd == "muda-lote":
            sys.stdout.write(muda_lote(a))
        elif a.cmd == "estimativa":
            sys.stdout.write(estimativa(a))
        else:
            sys.stdout.write(montar(a))
    except Erro as e:
        print(f"lancar.py: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
