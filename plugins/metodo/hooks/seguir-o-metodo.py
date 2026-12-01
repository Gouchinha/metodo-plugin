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
  perguntas desse bloco têm de estar escritas no chat — o início de cada
  pergunta e o rótulo de cada opção, sem contar maiúsculas, espaços a mais
  nem negrito. Lê do transcript SÓ o texto visível que o Claude escreveu desde a
  última mensagem dele (blocos `text` das mensagens do assistente), nunca
  blocos de pensamento nem resultados de ferramentas. Se falta alguma, recusa
  com o formato, uma vez por bloco: às vezes o texto visível fica no transcript
  como bloco de pensamento vazio, e a segunda tentativa do mesmo bloco passa
  para não entrar em ciclo. Cada opção tem de estar na linha do seu marcador
  (1a, 1b…), como palavra inteira. Sub-agentes passam.

Cada evento tem a sua função, escolhida em main() (EVENTOS). Uma guarda nova
(spec 031) é uma função e uma linha nessa tabela, mais a entrada no
hooks.json. A da spec 026 (só o Sonnet escreve código) vive à parte, em
so-sonnet-implementa.py, com entrada própria. Falhar nunca trava a mensagem nem a pergunta.
Testes: testar_seguir_o_metodo.py, ao lado.
"""
import importlib.util
import json
import os
import re
import subprocess
import sys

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
# «Modo: seguido» no início de uma linha (com «- », «* » ou negrito antes), o valor na mesma linha e
# sem «ou»/«/» a seguir (a pergunta «Modo: ciclo ou seguido?» não é uma resposta).
MODO_NO_TEXTO = re.compile(
    r"^[ \t]*(?:[-*][ \t]+)?(?:\*+)?modo(?:\*+)?[ \t]*:[ \t]*(?:\*+)?[ \t]*(seguido|ciclo)(?!\w)(?![ \t]*(?:/|ou\b))",
    re.IGNORECASE | re.MULTILINE)
MODO_NO_ROTULO = re.compile(r"\[(seguido|ciclo)\]", re.IGNORECASE)  # o rótulo da opção do seletor (skill ideia)
MODO_DA_SESSAO = re.compile(r"--sessao\s+modo=(seguido|ciclo)(?!\w)")  # o que `escolhas.py guardar … --so-sessao` imprime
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
    """042 US3.7: «seguido» ou «ciclo». Pela ordem do transcript, a última palavra manda: uma linha
    «Modo: …» (mensagens dele e texto visível do Claude), a resposta do AskUserQuestion com o rótulo
    «[seguido]»/«[ciclo]» e o `--sessao modo=…` que o `escolhas.py guardar … --so-sessao` imprime
    (tool_result de um Bash); a mensagem que chega é a mais recente. Sem nada, `escolhas.py valor
    modo` (variável METODO_MODO, docs/escolhas.md do repo, global); sem valor ou com erro, «ciclo»."""
    ultimo = None
    transcript = entrada.get("transcript_path") or ""
    if transcript.endswith(".jsonl") and os.path.isfile(transcript):
        seletores, bashes = set(), set()
        try:
            with open(transcript, encoding="utf-8", errors="replace") as f:
                for linha in f:
                    try:
                        d = json.loads(linha)
                    except ValueError:
                        continue
                    if ES.mensagem_humana(d):
                        texto = ES.texto_humano(d)
                    elif d.get("type") == "assistant":
                        seletores |= {b.get("id") for b in ES.blocos(d, "tool_use") if b.get("name") == "AskUserQuestion"}
                        bashes |= {b.get("id") for b in ES.blocos(d, "tool_use") if b.get("name") == "Bash"}
                        texto = "\n".join(b.get("text") or "" for b in ES.blocos(d, "text"))
                    elif d.get("type") == "user":
                        for b in ES.blocos(d, "tool_result"):
                            if b.get("is_error"):
                                continue
                            res = texto_resultado(b)
                            if b.get("tool_use_id") in seletores:
                                for m in MODO_NO_ROTULO.finditer(res):
                                    ultimo = m.group(1).lower()
                            elif b.get("tool_use_id") in bashes:
                                for m in MODO_DA_SESSAO.finditer(res):
                                    ultimo = m.group(1)
                        continue
                    else:
                        continue
                    for m in MODO_NO_TEXTO.finditer(texto):
                        ultimo = m.group(1).lower()
        except OSError:
            pass
    for m in MODO_NO_TEXTO.finditer(entrada.get("prompt") or ""):
        ultimo = m.group(1).lower()
    return ultimo or modo_pelo_escolhas(entrada.get("cwd") or os.getcwd())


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
    urls, fase = ES.varrer_transcript(transcript, entrada.get("cwd") or os.getcwd(), dict(resolvidos))
    prompt = entrada.get("prompt") or ""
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
            if any(b.get("tool_use_id") in perguntas and (not b.get("is_error") or PERGUNTAS_NO_CHAT in texto_resultado(b))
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
    """Sem maiúsculas, negrito/itálico/código nem espaços a mais: um ** ou dois espaços não recusam."""
    return " ".join(FORA_DA_COMPARACAO.sub("", texto).casefold().split())


def tem(palavras, texto):
    """`palavras` em `texto` como palavras inteiras: «sim» não casa com «simples»."""
    return re.search(r"(?<!\w)" + re.escape(palavras) + r"(?!\w)", texto) is not None


def assinatura(entrada_da_ferramenta):
    """O bloco de perguntas, para reconhecer a segunda tentativa do mesmo bloco."""
    return json.dumps(entrada_da_ferramenta, sort_keys=True, ensure_ascii=False, default=str)


def texto_resultado(bloco):
    c = bloco.get("content")
    if isinstance(c, list):
        return " ".join(b.get("text") or "" for b in c if isinstance(b, dict))
    return c if isinstance(c, str) else ""


def o_turno_ate_aqui(transcript):
    """(texto escrito no chat, blocos já tentados sem sucesso), desde a última mensagem dele.
    O texto é só o visível: os blocos `text` das mensagens do assistente, nunca `thinking` nem
    resultados de ferramentas. «Tentados»: as assinaturas dos AskUserQuestion deste turno que
    voltaram com erro (a recusa deste hook, seja qual for o formato do resultado)."""
    partes, perguntas, tentados = [], {}, set()
    with open(transcript, encoding="utf-8") as f:  # um transcript ilegível rebenta aqui e deixa passar
        for linha in f:
            try:
                d = json.loads(linha)
            except ValueError:
                continue
            if ES.mensagem_humana(d):
                partes, perguntas, tentados = [], {}, set()
                continue
            if d.get("type") == "assistant":
                partes += [b.get("text") or "" for b in ES.blocos(d, "text")]
            perguntas.update({b.get("id"): assinatura(b.get("input")) for b in ES.blocos(d, "tool_use")
                              if b.get("name") == "AskUserQuestion"})
            tentados |= {perguntas[b.get("tool_use_id")] for b in ES.blocos(d, "tool_result")
                         if b.get("is_error") and b.get("tool_use_id") in perguntas}
    return "\n".join(partes), tentados


def falta_no_chat(entrada_da_ferramenta, escrito):
    """True se falta o início de alguma pergunta, ou alguma opção na linha do seu marcador
    (`1a`, `2b`…); None se a entrada é estranha (e então deixa-se passar)."""
    perguntas = entrada_da_ferramenta.get("questions") if isinstance(entrada_da_ferramenta, dict) else None
    if not isinstance(perguntas, list) or not perguntas:
        return None
    texto = normalizar(escrito)
    linhas = [normalizar(l) for l in escrito.splitlines()]
    falta = False
    for n, p in enumerate(perguntas, 1):
        if not isinstance(p, dict) or not isinstance(p.get("question"), str) or not isinstance(p.get("options"), list):
            return None
        inicio = normalizar(" ".join(p["question"].split()[:PALAVRAS_DO_INICIO]))
        falta = falta or bool(inicio) and not tem(inicio, texto)
        for letra, o in zip("abcdefghijklmnopqrstuvwxyz", p["options"]):
            rotulo = normalizar(o.get("label") or "") if isinstance(o, dict) and isinstance(o.get("label"), str) else ""
            if rotulo and not any(tem(f"{n}{letra}", l) and tem(rotulo, l.split(f"{n}{letra}", 1)[1]) for l in linhas
                                  if f"{n}{letra}" in l):
                falta = True
    return falta


def perguntas_no_chat(entrada):
    """025 US2: recusa o AskUserQuestion se as perguntas e opções não estão escritas no chat."""
    if entrada.get("agent_id"):
        return  # sub-agente: ninguém lê o chat dele
    transcript = entrada.get("transcript_path") or ""
    if not transcript.endswith(".jsonl") or not os.path.isfile(transcript):
        return
    try:
        escrito, tentados = o_turno_ate_aqui(transcript)
    except (OSError, UnicodeDecodeError):
        return
    # Recusa uma vez por bloco: o texto visível às vezes fica no transcript como bloco de
    # pensamento vazio (visto em sessões reais) e aí o hook não o vê; a segunda tentativa
    # do mesmo bloco, no mesmo turno, passa. Um bloco novo volta a ser verificado.
    if assinatura(entrada.get("tool_input")) in tentados:
        return
    if falta_no_chat(entrada.get("tool_input"), escrito):
        negar(PERGUNTAS_NO_CHAT)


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


# (evento, ferramenta) → função; None na ferramenta: o evento não tem ferramenta
EVENTOS = {("UserPromptSubmit", None): a_cada_mensagem,
           ("PostToolUse", "AskUserQuestion"): depois_das_respostas,
           ("PreToolUse", "AskUserQuestion"): perguntas_no_chat}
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
    funcao = EVENTOS.get((evento, None if evento == "UserPromptSubmit" else entrada.get("tool_name")))
    if funcao:
        funcao(entrada)


if __name__ == "__main__":
    try:
        main()
    except Exception as erro:  # o método nunca pode travar a mensagem
        print(f"seguir-o-metodo: {erro}", file=sys.stderr)
