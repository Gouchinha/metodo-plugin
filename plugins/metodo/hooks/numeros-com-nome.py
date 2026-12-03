#!/usr/bin/env python3
"""Hook do plugin metodo: números com nome (spec 052, US2). Pedido dele,
2026-12-02 (issue #216): o Claude cita issues (#178), US (US2) e specs
(spec 045) sem dizer o que são, e ele não consegue ligar o número ao assunto.

- UserPromptSubmit: a cada mensagem dele, lê a última resposta do Claude no
  transcript (o texto visível: os blocos `text` e as narrações, nunca o
  pensamento nem resultados de ferramentas) e, se um `#N`, `USn` ou `spec NNN`
  aparece pela primeira vez sem nome, junta ao contexto um aviso com esses
  números e o formato certo (a regra «Números no chat», dada no arranque pelo
  pull-ao-arrancar.py). Não bloqueia nada.
- Conta como «com nome» a primeira menção seguida de travessão e texto
  (`#200 — nome`, também `–` ou ` - `) ou dentro de parênteses a seguir a uma
  palavra (`perguntas antes do seletor (#200)`). Só a primeira menção de cada
  número conta; blocos de código, código inline e URLs não contam.
- A «última resposta» é o texto do Claude entre as duas últimas mensagens dele,
  se a última já está gravada no transcript (é a que acabou de chegar); senão,
  o que vem depois da última mensagem dele.
- Sub-agentes (agent_id na entrada) não são avisados. Sem transcript, ilegível
  ou com qualquer erro, sai calado e com código 0.

Entrada própria no hooks.json, para não pisar o seguir-o-metodo.py.
"""
import base64
import importlib.util
import json
import os
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
MAXIMO = 8

CODIGO_EM_BLOCO = re.compile(r"```.*?(?:```|\Z)", re.S)
CODIGO_INLINE = re.compile(r"`[^`\n]*`")
URL = re.compile(r"https?://\S+")

NUMEROS = (
    (re.compile(r"(?<![\w/&])#(\d+)\b"), lambda m: f"#{m.group(1)}"),
    (re.compile(r"\bUS\d+(?:\.\d+)?\b"), lambda m: m.group(0)),
    (re.compile(r"\b[Ss]pecs?\s+(\d{3})\b"), lambda m: f"spec {m.group(1)}"),
)
TRAVESSAO = re.compile(r"[*`]*(?:\s*[—–]\s*|\s+-\s+)[^\s—–]")
PALAVRA_ANTES = re.compile(r"\w\s*$")


def estado_da_sessao():
    spec = importlib.util.spec_from_file_location("estado_da_sessao", os.path.join(AQUI, "estado-da-sessao.py"))
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def sem_nome(texto):
    """As chaves (`#200`, `US2`, `spec 052`) cuja primeira menção não tem nome, por ordem."""
    limpo = CODIGO_EM_BLOCO.sub(" ", texto)
    limpo = CODIGO_INLINE.sub(" ", limpo)
    limpo = URL.sub(" ", limpo)
    primeiras = {}
    for padrao, chave in NUMEROS:
        for m in padrao.finditer(limpo):
            k = chave(m)
            if k not in primeiras or m.start() < primeiras[k].start():
                primeiras[k] = m
    resultado = []
    for k, m in sorted(primeiras.items(), key=lambda par: par[1].start()):
        depois = limpo[m.end():]
        antes = limpo[:m.start()]
        com_travessao = TRAVESSAO.match(depois)
        entre_parenteses = antes.endswith("(") and PALAVRA_ANTES.search(antes[:-1])
        if not (com_travessao or entre_parenteses):
            resultado.append(k)
    return resultado


def e_narracao(bloco):
    """A plataforma grava às vezes o texto escrito a meio do turno como um bloco `thinking`
    com assinatura do tipo «narration»: é texto visível no chat, não pensamento (ver o
    seguir-o-metodo.py)."""
    try:
        return bool(bloco.get("thinking")) and b"narration" in base64.b64decode(str(bloco.get("signature")) + "==")[:40]
    except (ValueError, TypeError):
        return False


def texto_visivel(es, d):
    return [b.get("text") or "" for b in es.blocos(d, "text")] + \
           [b.get("thinking") or "" for b in es.blocos(d, "thinking") if e_narracao(b)]


def ultima_resposta(es, transcript, prompt):
    """O texto visível do Claude na última resposta (ver a docstring do módulo)."""
    turnos = [[]]  # o texto do assistente antes de cada mensagem humana; o último é o que vem depois da última
    humanas = []
    with open(transcript, encoding="utf-8") as f:
        for linha in f:
            try:
                d = json.loads(linha)
            except ValueError:
                continue
            if not isinstance(d, dict):
                continue
            if es.mensagem_humana(d):
                humanas.append(es.texto_humano(d))
                turnos.append([])
            elif d.get("type") == "assistant":
                turnos[-1] += texto_visivel(es, d)
    ja_gravado = bool(humanas) and humanas[-1].strip() == (prompt or "").strip()
    partes = turnos[-2] if ja_gravado else turnos[-1]
    return "\n".join(partes)


def aviso(chaves):
    lista = ", ".join(chaves[:MAXIMO])
    return (f"Números sem nome (spec 052): na tua última resposta, {lista} apareceram sem nome na primeira "
            "menção. Nesta resposta, dá o nome (e a sessão, se houver) na primeira menção: "
            "`#200 — perguntas antes do seletor (SKILL 2)`.")


def main():
    entrada = json.load(sys.stdin)
    if not isinstance(entrada, dict) or entrada.get("agent_id"):
        return
    transcript = entrada.get("transcript_path")
    if not transcript or not os.path.isfile(transcript):
        return
    chaves = sem_nome(ultima_resposta(estado_da_sessao(), transcript, entrada.get("prompt")))
    if chaves:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                                 "additionalContext": aviso(chaves)}}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as erro:  # o aviso nunca pode travar a mensagem
        print(f"numeros-com-nome: {erro}", file=sys.stderr)
