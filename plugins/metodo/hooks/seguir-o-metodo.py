#!/usr/bin/env python3
"""Hook do plugin metodo: o método sempre seguido (spec 004). Pedido dele,
2026-10-09: o Claude saltava o fluxo perguntar → spec → código consoante a
maneira como a sessão começava e depois das respostas às perguntas.

- UserPromptSubmit: a cada mensagem dele, uma linha "Método — …" com a fase
  e o passo seguinte (US2). A fase é a do estado-da-sessao.py — a mesma
  função (varrer_transcript) e o estado das PRs que ele já guardou. Uma
  skill escrita na própria mensagem (/metodo:us) ganha à do transcript; uma
  PR que ele ainda não guardou (corre em paralelo) conta como aberta. Só
  pergunta ao GitHub (gh api, REST) num gh pr merge sem número que ele ainda não resolveu.
- PostToolUse de AskUserQuestion: na triagem, depois das respostas dele,
  lembra que a seguir vem a spec e não o código (US3). Entrada própria no
  hooks.json: a spec 005 tira o AskUserQuestion do estado-da-sessao.py.
  Se ele fechou o seletor e responde no chat (spec 025, US3), o lembrete vem
  nessa mensagem (UserPromptSubmit), com a forma de a ler («1a, 2c»; texto
  livre = «Other»), e a resposta conta como pergunta respondida na guarda.
  Spec 042 (US3.7): numa sessão `seguido` (modo_da_sessao), a seguir à spec vem
  a implementação nesta sessão e não «código não»; a guarda não muda.
- PreToolUse de Edit/Write/MultiEdit/NotebookEdit: a primeira edição a
  código (dentro do repo, fora de docs/) numa sessão sem nenhuma skill
  metodo:* nem pergunta respondida é negada, uma vez por sessão (US4) — o
  Claude ou pergunta, ou diz porque é trivial e tenta de novo. Sub-agentes
  (agent_id na entrada) passam sempre.
- PreToolUse de AskUserQuestion (spec 025, US2): antes de o seletor abrir, as
  perguntas desse bloco têm de estar escritas no chat, na vertical — o início de
  cada pergunta numa linha que abre com o seu número (1.) e o rótulo de cada opção
  numa linha que abre com o seu marcador (1a, 1b…, palavra inteira); antes do
  marcador só espaços, tópico, citação ou negrito, por isso um parágrafo corrido
  é recusado (#265). A comparação ignora maiúsculas, acentos, pontuação, negrito, crases
  e o sufixo «(Recommended)»/«(Recomendada)» que o seletor acrescenta. Lê do
  transcript o texto que o Claude escreveu desde a última mensagem dele, no mesmo
  turno ou em mensagens anteriores: blocos `text` e as narrações (a plataforma
  grava às vezes o texto escrito antes de uma ferramenta como bloco `thinking`
  de assinatura «narration»); nunca pensamento verdadeiro nem resultados de
  ferramentas. Se falta alguma coisa, recusa dizendo o que falta (que pergunta,
  que opção). Depois de uma recusa no turno a verificação passa a ser tolerante,
  pela estrutura e só sobre o texto visível escrito depois da última recusa: sem
  texto nenhum (o texto às vezes não está no transcript quando o hook corre)
  passa; com texto que tenha, em início de linha, um marcador por pergunta (1.,
  2.…) e um por opção (1a, 1b…) do bloco que vai abrir, passa, sem comparar o
  texto (o Claude muda perguntas e rótulos entre tentativas, e uma regra «por
  bloco» recusava 2 a 5 vezes); com texto sem marcadores (um resumo em prosa)
  recusa outra vez, a dizer que um resumo não chega. No máximo duas recusas por
  turno: à terceira tentativa passa sempre, para nunca entrar em ciclo. Um
  seletor respondido volta a armar a guarda. Sub-agentes passam.

- Stop (spec 056): uma pergunta em texto livre no fim da resposta, sem seletor, é
  recusada (`decision: block`). Olha para o texto visível escrito depois da última
  ferramenta do turno (ou o `last_assistant_message` da entrada, se o transcript
  ainda não o tem): sem blocos de código, citações nem código em linha, se a última
  linha com texto acaba em «?» (ignorando negrito, aspas e parênteses a seguir) e o
  turno não abriu nenhum AskUserQuestion, o fim do turno é recusado a dizer que as
  perguntas vão como na triagem (lista numerada, depois o seletor). No máximo duas
  recusas por turno (contador em metodo-estado/pergunta-solta-<sessão>.json, por
  mensagem dele; o «Stop hook feedback» não conta como mensagem dele). Sem ninguém a
  ler passa: sub-agentes, `claude -p`/SDK (CLAUDE_CODE_ENTRYPOINT sdk*) e a ronda
  noturna. Mensagens a outras sessões são ferramentas e não contam. Falhar deixa parar.

Cada evento tem a sua função, escolhida em main() (EVENTOS). Uma guarda nova
(spec 031) é uma função e uma linha nessa tabela, mais a entrada no
hooks.json. A da spec 026 (só o Sonnet escreve código) vive à parte, em
so-sonnet-implementa.py, com entrada própria. Falhar nunca trava a mensagem nem a pergunta.
Testes: testar_seguir_o_metodo.py, ao lado.
"""
import base64
import importlib.util
import json
import os
import re
import subprocess
import sys
import unicodedata

AQUI = os.path.dirname(os.path.abspath(__file__))


def estado_da_sessao():
    spec = importlib.util.spec_from_file_location("estado_da_sessao", os.path.join(AQUI, "estado-da-sessao.py"))
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


ES = None  # carrega-se no main, dentro do try: um estado-da-sessao.py partido não trava nada
SKILL_NA_MENSAGEM = re.compile(r"^\s*/([\w:-]+)")

SEM_FASE = ("pedido novo: perguntas em escolha múltipla → spec (/metodo:ideia) → só depois código; "
            "bug → /metodo:depurar; US já especificada → /metodo:us")
POR_FASE = {
    "💡 triagem": "a seguir, mais perguntas ou a spec em docs/features/ com commit docs:; código não",
    "🐞 bug": "reproduzir com um teste que falha antes de corrigir; três tentativas falhadas → parar",
    "🔨 US": ("teste que falha primeiro; código por um sub-agente Sonnet se esta sessão não é Sonnet; "
              "um commit por US; CI verde antes de dar por feito"),
    "🔍 revisão": "achados → corrigir ou perguntar; PR com «Depois do merge, testar»",
    "🔴 CI vermelho": "CI verde e esperar o merge dele; não fazer push para a main",
    "🔵 PR aberto": "CI verde e esperar o merge dele; não fazer push para a main",
    "📄 PR docs": "spec à espera da aprovação dele; código só quando ele mandar implementar, por /metodo:us",
    "📦 entregue": ("entregue ao lançador: sem PR; esperar a PR do lote ou uma correção dele; "
                    "só arquivar com a PR do lote na main"),
    "🧩 a juntar": ("juntar as branches uma a uma, subir a versão uma vez, verificação completa, "
                    "um só push e uma só PR do lote"),
}
# Spec 042 US3.7: numa sessão `seguido`, o código depois da spec na mesma sessão é o caminho certo.
SEGUIDO_A_SEGUIR = ("a seguir, mais perguntas ou a spec em docs/features/ (commit docs:) e logo a "
                    "implementação nesta sessão, pelo /metodo:us, com uma PR no fim; "
                    "perguntas a meio continuam a ir a ele")
POR_FASE_SEGUIDO = {
    "💡 triagem": "modo seguido: " + SEGUIDO_A_SEGUIR,
    "📄 PR docs": ("modo seguido: a spec está feita; a implementação segue nesta sessão, pelo /metodo:us, "
                   "e a PR abre-se no fim; perguntas a meio continuam a ir a ele"),
}
RESPOSTAS_SEGUIDO = "Método — respostas recebidas, modo seguido: " + SEGUIDO_A_SEGUIR + "."
NO_CHAT = ("Método — esta mensagem responde no chat às perguntas do seletor que ficou fechado: "
           "«1a, 2c» são as opções do seletor; o texto livre vale como «Other».")
RESPOSTAS = ("Método — respostas recebidas: a seguir, mais perguntas ou a spec em docs/features/ "
             "(commit docs:); código não, até ele mandar implementar.")
GUARDA = ("Ainda não perguntaste nem há spec/US nesta sessão. Pedido novo → perguntas e spec "
          "(/metodo:ideia); bug → /metodo:depurar; US já especificada → /metodo:us. Se é mesmo trivial "
          "(ele pediu exatamente esta mudança), diz-lhe porquê numa linha e tenta de novo.")
PERGUNTAS_NO_CHAT = ("Escreve primeiro no chat as perguntas deste bloco (1., 2.; opções 1a, 1b; recomendada "
                     "marcada; uma linha por opção) e depois abre o seletor com as mesmas.")
PALAVRAS_DO_INICIO = 4  # da pergunta, basta o início: «Onde guardamos as respostas…» chega
FORA_DA_COMPARACAO = re.compile(r"[*_`]+")
SUFIXO_RECOMENDADA = re.compile(r"\s*[(\[]\s*(?:recommended|recomendad[ao])\s*[)\]]\s*$", re.I)
EDICOES = ("Edit", "Write", "MultiEdit", "NotebookEdit")
RECOMECA = "trabalho novo nesta sessão → recomeça: perguntas → spec → código"


def linha_do_metodo(estado, modo="ciclo"):
    if not estado:
        return f"Método — {SEM_FASE}."
    chave = "🔨 US" if ES.US_COM_NUMERO.fullmatch(estado) else estado
    por_fase = {**POR_FASE, **POR_FASE_SEGUIDO} if modo == "seguido" else POR_FASE
    return f"Método — {estado}: {por_fase.get(chave, RECOMECA)}."


def modo_pelo_escolhas(cwd):
    """O `escolhas.py valor modo` (variável, docs/escolhas.md do repo, global): «seguido» ou «ciclo»."""
    try:
        r = subprocess.run([sys.executable, os.path.join(AQUI, "..", "escolhas.py"), "valor", "modo"],
                           cwd=cwd or None, capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return "ciclo"
    palavras = r.stdout.split()
    return "seguido" if r.returncode == 0 and palavras and palavras[0] == "seguido" else "ciclo"


def modo_da_sessao(entrada):
    """042 US3.7: «seguido» ou «ciclo». As regras de leitura do transcript (a última palavra manda)
    vivem no estado-da-sessao.py (051); sem nada, `escolhas.py valor modo` (variável METODO_MODO,
    docs/escolhas.md do repo, global); sem valor ou com erro, «ciclo»."""
    return (ES.modo_no_transcript(entrada.get("transcript_path") or "", entrada.get("prompt") or "")
            or modo_pelo_escolhas(entrada.get("cwd") or os.getcwd()))


def prs_guardadas(sess):
    """O estado das PRs que o estado-da-sessao.py já guardou para esta sessão (só leitura)."""
    try:
        with open(os.path.join(ES.config_dir(), "metodo-estado", f"titulo-{sess}.json")) as f:
            dados = json.load(f)
    except (OSError, ValueError):
        return {}, {}
    if not isinstance(dados, dict):
        return {}, {}
    return dados.get("prs") or {}, dados.get("resolvidos") or {}


def estado_atual(entrada):
    """A fase (ou o estado das PRs) desta sessão, ou None sem transcript."""
    transcript = entrada.get("transcript_path") or ""
    if not transcript.endswith(".jsonl") or not os.path.isfile(transcript):
        return None
    prs, resolvidos = prs_guardadas(entrada.get("session_id") or "sem-id")
    prompt = entrada.get("prompt") or ""
    urls, fase, _ = ES.varrer_transcript(transcript, entrada.get("cwd") or os.getcwd(), dict(resolvidos),
                                         ES.lote_da_sessao(transcript, prompt))
    m = SKILL_NA_MENSAGEM.match(prompt) or ES.COMANDO_MAO.search(prompt)
    if m and ES.fase_por_skill(m.group(1)) is not ES.SEM_MUDANCA:
        fase = ES.fase_por_skill(m.group(1))
    sem_estado = {"state": "OPEN", "ci_vermelho": False, "testar": False}
    return ES.estado_atual(fase, {u: prs[u] if isinstance(prs.get(u), dict) else sem_estado for u in urls})


def raiz_do_repo(pasta):
    try:
        r = subprocess.run(["git", "-C", pasta, "rev-parse", "--show-toplevel"],
                           capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return os.path.realpath(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else None


def e_codigo(caminho, cwd):
    """Dentro do repo git da sessão (ou de um worktree dele) e fora de docs/."""
    if not caminho or not raiz_do_repo(cwd):
        return False
    caminho = os.path.realpath(os.path.join(cwd, caminho))
    pasta = os.path.dirname(caminho)
    while not os.path.isdir(pasta):  # um ficheiro novo numa pasta que ainda não existe
        pasta = os.path.dirname(pasta)
    raiz = raiz_do_repo(pasta)  # a do próprio ficheiro: um worktree em .claude/worktrees tem a sua
    if not raiz:
        return False
    rel = os.path.relpath(caminho, raiz)
    return not rel.startswith("..") and rel.split(os.sep)[0] != "docs"


INTERRUPCAO = "[Request interrupted"  # o que o Claude Code escreve quando ele fecha o seletor: não é resposta


def respostas_no_chat(transcript):
    """025 US3: (houve resposta no chat, texto da última mensagem dele se foi uma, à espera de uma).
    Um AskUserQuestion que ficou sem resposta (fechado, recusado ou sem resultado) deixa a
    pergunta à espera; a mensagem dele a seguir é a resposta, no chat. Um seletor respondido
    depois (por exemplo, à segunda tentativa) tira a pergunta de espera."""
    houve = espera = False
    ultima = None
    perguntas = set()
    with open(transcript, encoding="utf-8", errors="replace") as f:
        for linha in f:
            try:
                d = json.loads(linha)
            except ValueError:
                continue
            if ES.mensagem_humana(d):
                texto = " ".join(ES.texto_humano(d).split())
                if not texto.startswith(INTERRUPCAO):
                    ultima, houve, espera = texto if espera else None, houve or espera, False
                continue
            novas = {b.get("id") for b in ES.blocos(d, "tool_use") if b.get("name") == "AskUserQuestion"}
            perguntas |= novas
            espera = espera or bool(novas)
            # respondido no seletor, ou recusado por este hook (ele nunca viu o seletor): já não espera
            if any(b.get("tool_use_id") in perguntas and (not b.get("is_error") or PERGUNTAS_NO_CHAT in ES.texto_resultado(b))
                   for b in ES.blocos(d, "tool_result")):
                espera = False
    return houve, ultima, espera


def ja_no_metodo(transcript):
    """Já houve uma skill metodo:* (chamada ou escrita à mão) ou uma pergunta respondida — no
    seletor ou, com o seletor fechado, no chat (025 US3)."""
    perguntas = set()
    with open(transcript, encoding="utf-8", errors="replace") as f:
        for linha in f:
            try:
                d = json.loads(linha)
            except ValueError:
                continue
            if ES.mensagem_humana(d):
                m = ES.COMANDO_MAO.search(ES.texto_humano(d))
                if m and m.group(1).startswith("metodo:"):
                    return True
                continue
            for b in ES.blocos(d, "tool_use"):
                if b.get("name") == "Skill" and str((b.get("input") or {}).get("skill") or "").lstrip("/").startswith("metodo:"):
                    return True
                if b.get("name") == "AskUserQuestion":
                    perguntas.add(b.get("id"))
            for b in ES.blocos(d, "tool_result"):
                if b.get("tool_use_id") in perguntas and not b.get("is_error"):
                    return True
    return respostas_no_chat(transcript)[0]


def marca_da_guarda(sess):
    return os.path.join(ES.config_dir(), "metodo-estado", f"guarda-{sess}")


def ja_negou(sess):
    """Marca que a guarda negou nesta sessão; devolve se já o tinha feito. O_EXCL:
    várias edições em paralelo na mesma mensagem — só uma é negada."""
    marca = marca_da_guarda(sess)
    os.makedirs(os.path.dirname(marca), exist_ok=True)
    try:
        os.close(os.open(marca, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    except FileExistsError:
        return True
    return False


def guarda(entrada):
    """004 US4: a primeira edição a código numa sessão sem método é negada, uma vez."""
    sess = entrada.get("session_id")
    if entrada.get("agent_id") or not sess:
        return
    if os.path.exists(marca_da_guarda(sess)):
        return  # já negou: daqui em diante passa tudo, sem ler o transcript
    transcript = entrada.get("transcript_path") or ""
    if not transcript.endswith(".jsonl") or not os.path.isfile(transcript):
        return
    ferramenta = entrada.get("tool_input") or {}
    caminho = ferramenta.get("file_path") or ferramenta.get("notebook_path")
    if not e_codigo(caminho, entrada.get("cwd") or os.getcwd()) or ja_no_metodo(transcript):
        return
    if ja_negou(sess):
        return
    negar(GUARDA)


def normalizar(texto):
    """Para comparar: sem negrito/itálico/código, maiúsculas, acentos nem pontuação (tudo o que não
    é letra ou número vira um espaço): «**Sim, funde.**» e «sim funde» são o mesmo texto."""
    texto = unicodedata.normalize("NFD", FORA_DA_COMPARACAO.sub("", texto).casefold())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w]+", " ", texto.replace("_", " ")).split())


def rotulo_normalizado(rotulo):
    """O rótulo da opção sem o sufixo que a convenção do seletor acrescenta: «Sim (Recommended)»."""
    return normalizar(SUFIXO_RECOMENDADA.sub("", rotulo))


def tem(palavras, texto):
    """`palavras` em `texto` como palavras inteiras: «sim» não casa com «simples»."""
    return re.search(r"(?<!\w)" + re.escape(palavras) + r"(?!\w)", texto) is not None


ABRE_A_LINHA = r"^[\s>*_\-•·]*"  # o que pode vir antes do marcador: espaços, citação, negrito, tópico


def depois_do_marcador(marcador, linha):
    """O que vem na linha a seguir ao marcador («1a», «1.»), já normalizado, ou None se o marcador
    não abre a linha (#265: num parágrafo corrido, «… 1a. Sim, 1b. Não» não conta)."""
    m = re.match(ABRE_A_LINHA + marcador, linha, re.I)
    return normalizar(linha[m.end():]) if m else None


def assinatura(entrada_da_ferramenta):
    """O bloco de perguntas (para diagnóstico)."""
    return json.dumps(entrada_da_ferramenta, sort_keys=True, ensure_ascii=False, default=str)


def e_narracao(bloco):
    """A plataforma grava às vezes o texto que o Claude escreve a meio do turno (antes de uma
    ferramenta) como um bloco `thinking` cuja assinatura é do tipo «narration»: é texto visível no
    chat, não pensamento. Os `thinking` verdadeiros vêm vazios (visto em transcripts reais)."""
    try:
        return bool(bloco.get("thinking")) and b"narration" in base64.b64decode(str(bloco.get("signature")) + "==")[:40]
    except (ValueError, TypeError):
        return False


def texto_visivel(d):
    """Os blocos `text` de uma mensagem do assistente e as narrações (ver e_narracao)."""
    return [b.get("text") or "" for b in ES.blocos(d, "text")] + \
           [b.get("thinking") or "" for b in ES.blocos(d, "thinking") if e_narracao(b)]


def o_turno_ate_aqui(transcript):
    """(texto escrito no chat, recusas por gastar, texto escrito depois da última recusa), desde a
    última mensagem dele. O texto é o
    visível: os blocos `text` das mensagens do assistente e as narrações, nunca o pensamento
    nem resultados de ferramentas. «Recusas por gastar»: quantos AskUserQuestion deste turno
    voltaram com erro (a recusa deste hook, seja qual for o formato do resultado, ou o seletor
    fechado) sem que um seletor tenha sido respondido depois — seja ou não o mesmo bloco, porque
    o Claude reescreve o bloco entre tentativas. O terceiro valor é o texto visível escrito depois
    do último AskUserQuestion recusado."""
    partes, perguntas, recusas, depois = [], set(), 0, []
    with open(transcript, encoding="utf-8") as f:  # um transcript ilegível rebenta aqui e deixa passar
        for linha in f:
            try:
                d = json.loads(linha)
            except ValueError:
                continue
            if ES.mensagem_humana(d):
                partes, perguntas, recusas, depois = [], set(), 0, []
                continue
            if d.get("type") == "assistant":
                partes += texto_visivel(d)
                depois += texto_visivel(d)
            perguntas |= {b.get("id") for b in ES.blocos(d, "tool_use") if b.get("name") == "AskUserQuestion"}
            for b in ES.blocos(d, "tool_result"):
                if b.get("tool_use_id") in perguntas:
                    recusas = recusas + 1 if b.get("is_error") else 0
                    if b.get("is_error"):
                        depois = []
    return "\n".join(partes), recusas, "\n".join(depois)


def sem_marcadores(entrada_da_ferramenta, escrito):
    """Verificação tolerante (depois de uma recusa): os marcadores que faltam em início de linha
    (`1.` por pergunta, `1a` por opção), sem comparar texto; None se a entrada é estranha."""
    perguntas = entrada_da_ferramenta.get("questions") if isinstance(entrada_da_ferramenta, dict) else None
    if not isinstance(perguntas, list) or not perguntas:
        return None
    faltas = []
    for n, p in enumerate(perguntas, 1):
        if not isinstance(p, dict) or not isinstance(p.get("options"), list):
            return None
        if not re.search(rf"^[\s*_-]*{n}\s*[.)](?!\d)", escrito, re.M):
            faltas.append(f"{n}.")
        for letra, _ in zip("abcdefghijklmnopqrstuvwxyz", p["options"]):
            if not re.search(rf"^[\s*_-]*{n}{letra}(?!\w)", escrito, re.M):
                faltas.append(f"{n}{letra}")
    return faltas


def falta_no_chat(entrada_da_ferramenta, escrito):
    """O que falta no chat: o início de alguma pergunta, ou alguma opção na linha do seu marcador
    (`1a`, `2b`…), cada falta descrita (lista vazia = está tudo); None se a entrada é estranha
    (e então deixa-se passar)."""
    perguntas = entrada_da_ferramenta.get("questions") if isinstance(entrada_da_ferramenta, dict) else None
    if not isinstance(perguntas, list) or not perguntas:
        return None
    linhas = escrito.splitlines()
    faltas = []
    for n, p in enumerate(perguntas, 1):
        if not isinstance(p, dict) or not isinstance(p.get("question"), str) or not isinstance(p.get("options"), list):
            return None
        inicio = normalizar(" ".join(p["question"].split()[:PALAVRAS_DO_INICIO]))
        if inicio and not any((r := depois_do_marcador(rf"{n}\s*[.)](?!\d)", l)) is not None and tem(inicio, r)
                              for l in linhas):
            faltas.append(f"a pergunta {n} («{' '.join(p['question'].split()[:PALAVRAS_DO_INICIO])}…») "
                          f"numa linha que abre com {n}.")
        for letra, o in zip("abcdefghijklmnopqrstuvwxyz", p["options"]):
            etiqueta = o.get("label") if isinstance(o, dict) and isinstance(o.get("label"), str) else ""
            rotulo = rotulo_normalizado(etiqueta)
            if rotulo and not any((r := depois_do_marcador(rf"{n}{letra}(?!\w)", l)) is not None and tem(rotulo, r)
                                  for l in linhas):
                faltas.append(f"a opção {n}{letra} («{SUFIXO_RECOMENDADA.sub('', etiqueta).strip()}») numa linha que abre com {n}{letra}")
    return faltas


def perguntas_no_chat(entrada):
    """025 US2: recusa o AskUserQuestion se as perguntas e opções não estão escritas no chat."""
    if entrada.get("agent_id"):
        return  # sub-agente: ninguém lê o chat dele
    transcript = entrada.get("transcript_path") or ""
    if not transcript.endswith(".jsonl") or not os.path.isfile(transcript):
        return
    try:
        escrito, recusas, depois = o_turno_ate_aqui(transcript)
    except (OSError, UnicodeDecodeError):
        return
    # Depois de uma recusa neste turno a verificação é tolerante, só pela estrutura e só sobre o texto
    # escrito depois dela: o Claude reescreve perguntas e rótulos entre tentativas (visto em sessões
    # reais, 2 a 5 recusas seguidas) e o texto às vezes não está no transcript quando o hook corre,
    # por isso sem texto passa e com marcadores passa; um resumo em prosa é recusado outra vez. À
    # terceira tentativa passa sempre. Um seletor respondido volta a armar a guarda.
    if recusas >= 2:
        return
    if recusas:
        if not depois.strip():
            return
        faltas = sem_marcadores(entrada.get("tool_input"), depois)
        if faltas:
            negar(f"{PERGUNTAS_NO_CHAT} Um resumo não chega: escreve no texto visível cada pergunta numa "
                  f"linha com o número (1., 2.) e cada opção na sua linha com o marcador 1a, 1b…; "
                  f"faltam {', '.join(faltas)}. A próxima tentativa passa.")
        return
    faltas = falta_no_chat(entrada.get("tool_input"), escrito)
    if faltas:
        negar(f"{PERGUNTAS_NO_CHAT} Falta no chat: {'; '.join(faltas)}.")


def negar(razao):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": razao}}, ensure_ascii=False))


def contexto(evento, texto):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": evento, "additionalContext": texto}},
                     ensure_ascii=False))


def responde_no_chat(entrada):
    """025 US3: a mensagem que ele está a mandar responde a um seletor que ficou fechado?
    O transcript pode já a ter (a última mensagem dele) ou ainda não (a pergunta à espera)."""
    _, ultima, espera = respostas_no_chat(entrada["transcript_path"])
    return espera or ultima is not None and ultima == " ".join((entrada.get("prompt") or "").split())


def a_cada_mensagem(entrada):
    """004 US2: a linha «Método — …» com a fase e o passo seguinte. 025 US3: se a mensagem
    responde no chat a um seletor fechado, também o lembrete da triagem e como a ler."""
    estado = estado_atual(entrada)
    if estado is None:
        return
    modo = modo_da_sessao(entrada)
    linhas = [linha_do_metodo(estado, modo)]
    if responde_no_chat(entrada):
        linhas += [RESPOSTAS_SEGUIDO if modo == "seguido" else RESPOSTAS] if estado == "💡 triagem" else []
        linhas.append(NO_CHAT)
    contexto("UserPromptSubmit", "\n".join(linhas))


def depois_das_respostas(entrada):
    """004 US3: na triagem, depois das respostas no seletor, spec e não código."""
    if estado_atual(entrada) == "💡 triagem":
        contexto("PostToolUse", RESPOSTAS_SEGUIDO if modo_da_sessao(entrada) == "seguido" else RESPOSTAS)

RAZAO_PERGUNTA_SOLTA = ("Acabaste a resposta com uma pergunta em texto livre. As perguntas a ele vão como na "
                        "triagem (spec 025 e 056): primeiro a lista numerada no chat (1., 2.; opções 1a, 1b; "
                        "recomendada marcada; uma linha por opção), depois o seletor AskUserQuestion com as "
                        "mesmas. Se não era uma pergunta para ele, reescreve a última linha sem «?».")
RECUSAS_POR_TURNO = 2
FEEDBACK_DO_STOP = "Stop hook feedback"
MARCA_DA_RONDA = "É de noite, ninguém está a ver"
CERCAS = re.compile(r"```.*?(?:```|\Z)", re.S)
CODIGO_EM_LINHA = re.compile(r"`[^`\n]*`")
FECHO = " \t*_»\"')]"


def a_ultima_linha_e_pergunta(texto):
    """056: a última linha com texto (sem cercas, citações nem código em linha) acaba em «?»?"""
    texto = CODIGO_EM_LINHA.sub("", CERCAS.sub("", texto))
    linhas = [l for l in texto.splitlines() if l.strip() and not l.lstrip().startswith(">")]
    return bool(linhas) and linhas[-1].rstrip(FECHO).endswith("?")


def o_turno_para_parar(transcript):
    """(texto final, houve AskUserQuestion, nº de mensagens dele, primeira mensagem dele). O texto
    final é o visível depois da última ferramenta do turno; o «Stop hook feedback» não é mensagem dele
    (não reinicia o turno) mas limpa o texto final."""
    final, seletor, humanas, primeira = [], False, 0, None
    with open(transcript, encoding="utf-8") as f:
        for linha in f:
            try:
                d = json.loads(linha)
            except ValueError:
                continue
            if ES.mensagem_humana(d):
                texto = " ".join(ES.texto_humano(d).split())
                if primeira is None:
                    primeira = texto
                if texto.startswith(FEEDBACK_DO_STOP):
                    final = []
                else:
                    final, seletor, humanas = [], False, humanas + 1
                continue
            if d.get("type") != "assistant":
                continue
            if ES.blocos(d, "tool_use"):
                seletor = seletor or any(b.get("name") == "AskUserQuestion" for b in ES.blocos(d, "tool_use"))
                final = []
                continue
            final += texto_visivel(d)
    return "\n".join(final), seletor, humanas, primeira or ""


def pergunta_solta(entrada):
    """056 US1 e US2: no Stop, recusa o fim do turno se a resposta acaba numa pergunta em texto livre."""
    sess = entrada.get("session_id")
    if entrada.get("agent_id") or not sess or os.environ.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk"):
        return
    transcript = entrada.get("transcript_path") or ""
    if not transcript.endswith(".jsonl") or not os.path.isfile(transcript):
        return
    try:
        final, seletor, turno, primeira = o_turno_para_parar(transcript)
    except (OSError, UnicodeDecodeError):
        return
    if seletor or MARCA_DA_RONDA in primeira:
        return
    if not final.strip() and isinstance(entrada.get("last_assistant_message"), str):
        final = entrada["last_assistant_message"]  # o transcript pode ainda não o ter gravado
    if not a_ultima_linha_e_pergunta(final):
        return
    ficheiro = os.path.join(ES.config_dir(), "metodo-estado", f"pergunta-solta-{sess}.json")
    recusas = 0
    try:
        with open(ficheiro, encoding="utf-8") as f:
            estado = json.load(f)
        if isinstance(estado, dict) and estado.get("turno") == turno and isinstance(estado.get("recusas"), int):
            recusas = estado["recusas"]
    except (OSError, ValueError):
        pass
    if recusas >= RECUSAS_POR_TURNO:
        return
    os.makedirs(os.path.dirname(ficheiro), exist_ok=True)
    with open(ficheiro, "w", encoding="utf-8") as f:
        json.dump({"turno": turno, "recusas": recusas + 1}, f)
    print(json.dumps({"decision": "block", "reason": RAZAO_PERGUNTA_SOLTA}, ensure_ascii=False))


# (evento, ferramenta) → função; None na ferramenta: o evento não tem ferramenta
EVENTOS = {("UserPromptSubmit", None): a_cada_mensagem,
           ("PostToolUse", "AskUserQuestion"): depois_das_respostas,
           ("PreToolUse", "AskUserQuestion"): perguntas_no_chat,
           ("Stop", None): pergunta_solta}
EVENTOS.update({("PreToolUse", f): guarda for f in EDICOES})


def main():
    global ES
    try:
        entrada = json.load(sys.stdin)
    except ValueError:
        return
    if not isinstance(entrada, dict):
        return
    ES = estado_da_sessao()
    evento = entrada.get("hook_event_name")
    funcao = EVENTOS.get((evento, None if evento in ("UserPromptSubmit", "Stop") else entrada.get("tool_name")))
    if funcao:
        funcao(entrada)


if __name__ == "__main__":
    try:
        main()
    except Exception as erro:  # o método nunca pode travar a mensagem
        print(f"seguir-o-metodo: {erro}", file=sys.stderr)
