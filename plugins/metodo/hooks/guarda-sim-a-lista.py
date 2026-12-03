#!/usr/bin/env python3
"""Hook PreToolUse (mcp__claude-code-remote__create_session) do plugin metodo:
o lançador só lança sessões depois do «sim» dele à lista — spec 046, US1.

Numa sessão que é lançador (chamou a skill `metodo:lancador`, ou ele escreveu
`/metodo:lancador`), recusa o `create_session` a menos que, depois da última lista
mostrada (uma mensagem do Claude com linhas `N. «nome» — …`), haja um «sim»:
- uma mensagem dele com números de itens ou «todas», «todos», «tudo», «sim», «lança», «ok»
  (a começar por «não», ou com «espera», «aguarda», «ainda não», «deixa-me ver», não conta; as
  respostas às perguntas do modo, merge e ronda — «1a», «ronda sim», «ciclo», «teu»… — também não;
  os números só contam se forem itens da última lista);
- a resposta em texto livre («Other») de um `AskUserQuestion`, com as mesmas palavras
  ou números. Escolher opções do seletor nunca conta, nem uma multi-escolha (labels juntos por «, »).
Não contam: texto injetado (isMeta, origem que não seja humana, envelopes `<…>`) nem
resultados de ferramentas. Os que esperam lançam-se mais tarde com o «sim» já dado,
enquanto não aparecer outra lista.

Fora do lançador, com outra ferramenta ou a falhar (transcrição ilegível, JSON partido)
não escreve nada: um hook partido nunca trava a sessão.
Testes: testar_guarda_sim_a_lista.py, ao lado.
"""
import json
import re
import sys
import unicodedata

FERRAMENTA = "mcp__claude-code-remote__create_session"
LINHA_DA_LISTA = re.compile(r"^\s*(\d+)\.\s+«[^»\n]+»\s+[—–-]", re.MULTILINE)
COMANDO = "<command-name>/metodo:lancador</command-name>"
PALAVRAS_SIM = re.compile(r"\b(?:todas|todos|tudo|sim|lanca|lancem|ok)\b")
NUMERO = re.compile(r"\b\d+\b")
# respostas às três perguntas do lançador (modo, merge, ronda): não são «sim» à lista
RESPOSTA_ABC = re.compile(r"\b\d+\s*[a-c]\b")
RESPOSTA_COM_PALAVRA = re.compile(r"\b(?:modo|merge|ronda)\b(?:\s*:?\s*\w+)?")
RESPOSTA_SOLTA = re.compile(r"\b(?:seguido|ciclo|teu|dele|automatico)\b")
ESPERA = re.compile(r"\b(?:espera|esperar|aguarda|ainda nao|deixa[- ]me ver|antes de lancar)\b")
PAR = re.compile(r'"((?:[^"\\]|\\.)*)"="((?:[^"\\]|\\.)*)"')
SUFIXO = " (Recommended)"

MOTIVO_SEM_LISTA = ("Spec 046: o lançador só lança depois de mostrar a lista (`N. «nome» — …`) e de ele "
                    "responder com os itens, «todas» ou «sim». Ainda não há lista nesta conversa.")
MOTIVO_SEM_SIM = ("Spec 046: depois da última lista ele ainda não escolheu os itens. Escolher o modo, o "
                  "merge ou a ronda não conta: pede-lhe os números, «todas» ou «sim», e espera pela resposta.")


def conteudo(d):
    return (d.get("message") or {}).get("content")


def blocos(d, tipo):
    c = conteudo(d)
    if not isinstance(c, list):
        return []
    return [b for b in c if isinstance(b, dict) and b.get("type") == tipo]


def texto_de(d):
    """O texto de uma mensagem (string ou blocos `text`)."""
    c = conteudo(d)
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return " ".join(b.get("text") or "" for b in c
                        if isinstance(b, dict) and b.get("type") == "text")
    return ""


def origem_humana(d):
    origem = d.get("origin")
    return not origem or (isinstance(origem, dict) and origem.get("kind") in (None, "human"))


def mensagem_humana(d):
    """Texto escrito por ele, ou None (resultado de ferramenta, injetado, de outra origem)."""
    if d.get("type") != "user" or d.get("isMeta") or not origem_humana(d):
        return None
    if blocos(d, "tool_result"):
        return None
    t = texto_de(d).strip()
    return None if not t or t.startswith("<") else t


def sem_acentos(t):
    return "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c))


def e_sim(t, itens=()):
    """`itens`: os números das linhas da última lista; só esses contam como números."""
    t = sem_acentos(t).lower().strip()
    t = re.sub(r"^[\W_]+", "", t)
    if re.match(r"nao\b", t) or ESPERA.search(t):
        return False
    t = RESPOSTA_ABC.sub(" ", t)
    t = RESPOSTA_COM_PALAVRA.sub(" ", t)
    t = RESPOSTA_SOLTA.sub(" ", t)
    if any(int(n) in itens for n in NUMERO.findall(t)):
        return True
    return bool(PALAVRAS_SIM.search(t))


def e_lancador(linhas):
    for _, d in linhas:
        for b in blocos(d, "tool_use"):
            skill = (b.get("input") or {}).get("skill") if b.get("name") == "Skill" else None
            if isinstance(skill, str) and (skill == "lancador" or skill.endswith(":lancador")):
                return True
        if d.get("type") == "user":
            t = texto_de(d)
            if COMANDO in t or t.lstrip().startswith("/metodo:lancador"):
                return True
    return False


def ultima_lista(linhas):
    pos = None
    for i, d in linhas:
        if d.get("type") == "assistant" and LINHA_DA_LISTA.search(texto_de(d)):
            pos = i
    return pos


def itens_da_lista(linhas, pos):
    """Os números das linhas `N. «nome» — …` da mensagem na posição `pos`."""
    for i, d in linhas:
        if i == pos:
            return {int(n) for n in LINHA_DA_LISTA.findall(texto_de(d))}
    return set()


def sem_sufixo(t):
    return t[:-len(SUFIXO)] if t.endswith(SUFIXO) else t


def respostas_livres(linhas, depois):
    """Respostas em texto livre («Other») dos AskUserQuestion depois da posição `depois`."""
    labels = {}
    for _, d in linhas:
        for b in blocos(d, "tool_use"):
            if b.get("name") != "AskUserQuestion":
                continue
            todos = set()
            for q in (b.get("input") or {}).get("questions") or []:
                for o in (q or {}).get("options") or []:
                    if isinstance(o, dict) and isinstance(o.get("label"), str):
                        todos.add(sem_sufixo(o["label"]))
            labels[b.get("id")] = todos
    livres = []
    for i, d in linhas:
        if i <= depois or d.get("type") != "user":
            continue
        for b in blocos(d, "tool_result"):
            if b.get("tool_use_id") not in labels:
                continue
            c = b.get("content")
            if isinstance(c, list):
                c = " ".join(x.get("text") or "" for x in c if isinstance(x, dict))
            if not isinstance(c, str):
                continue
            for _, resp in PAR.findall(c):
                conhecidos = labels[b.get("tool_use_id")]
                # multi-escolha: os labels escolhidos vêm juntos por ", "
                if not all(sem_sufixo(p) in conhecidos for p in resp.split(", ")) \
                        and sem_sufixo(resp) not in conhecidos:
                    livres.append(resp)
    return livres


def ha_sim(linhas, depois):
    itens = itens_da_lista(linhas, depois)
    for i, d in linhas:
        if i > depois:
            t = mensagem_humana(d)
            if t is not None and e_sim(t, itens):
                return True
    return any(e_sim(r, itens) for r in respostas_livres(linhas, depois))


def ler(caminho):
    linhas = []
    with open(caminho, encoding="utf-8") as f:
        for i, linha in enumerate(f):
            try:
                d = json.loads(linha)
            except ValueError:
                continue
            if isinstance(d, dict):
                linhas.append((i, d))
    return linhas


def recusar(motivo):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": motivo}}, ensure_ascii=False))


def main():
    entrada = json.load(sys.stdin)
    if entrada.get("tool_name") != FERRAMENTA:
        return
    linhas = ler(entrada["transcript_path"])
    if not e_lancador(linhas):
        return
    lista = ultima_lista(linhas)
    if lista is None:
        return recusar(MOTIVO_SEM_LISTA)
    if not ha_sim(linhas, lista):
        recusar(MOTIVO_SEM_SIM)


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001 — um hook partido nunca trava a sessão
        pass
    sys.exit(0)
