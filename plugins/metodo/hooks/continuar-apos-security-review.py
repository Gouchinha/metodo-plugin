#!/usr/bin/env python3
"""Hook Stop do plugin metodo: o /security-review não fecha o turno.
Pedido dele, 2026-10-09.

O prompt do /security-review acaba em "Your final reply must contain the
markdown report and nothing else", e o Claude, a meio do /metodo:pr, parava
ali — o relatório escrito, a PR por abrir, e ele a ter de perguntar "e agora?".

Se, desde a última mensagem dele, o Claude chamou o /security-review (a
ferramenta Skill) e depois disso não abriu nem atualizou a PR, bloqueia a
paragem e manda seguir o /metodo:pr. Deixa parar quando:
- já bloqueou por esta revisão (uma vez só; guarda-se em ficheiro, porque o
  stop_hook_active também vem ligado quando foi outro hook Stop a bloquear);
- há um sub-agente em fundo por responder (as lacunas): o Claude está à
  espera dele, e a notificação de fim abre um turno novo;
- foi ele a pedir a revisão — com /security-review, que não passa pela
  ferramenta Skill, ou por palavras na última mensagem.

Falhar nunca trava a paragem. Testes: testar_continuar_apos_security_review.py,
ao lado deste ficheiro.
"""
import json
import os
import re
import sys

PR_PELO_GH = re.compile(r"\bgh\s+pr\s+(create|edit)\b")
PR_PELO_MCP = ("create_pull_request", "update_pull_request")
PEDIDO_DELE = re.compile(r"security[\s-]*review|revis[aã]o\s+de\s+seguran[cç]a", re.IGNORECASE)

RAZAO = (
    "O /security-review pede que a resposta final seja só o relatório, mas isso "
    "não fecha o trabalho: a PR ainda não foi aberta nem atualizada depois dele. "
    "Segue o /metodo:pr a partir do passo 5 — verifica e trata os achados, põe na "
    "descrição o que a revisão apontou e o destino de cada achado, e abre ou "
    "atualiza a PR. Se precisas de uma decisão dele, pergunta com AskUserQuestion; "
    "se não havia PR a abrir, diz porquê e para."
)


def config_dir():
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")


def conteudo(d):
    return (d.get("message") or {}).get("content")


def mensagem_humana(d):
    """Uma mensagem dele (não um resultado de ferramenta nem texto injetado)."""
    if d.get("type") != "user" or d.get("isMeta"):
        return False
    c = conteudo(d)
    if isinstance(c, str):
        return True
    return isinstance(c, list) and not any(
        isinstance(b, dict) and b.get("type") == "tool_result" for b in c)


def texto_humano(d):
    c = conteudo(d)
    if isinstance(c, str):
        return c
    return " ".join(b.get("text") or "" for b in c if isinstance(b, dict))


def blocos(d, tipo):
    c = conteudo(d)
    if not isinstance(c, list):
        return []
    return [b for b in c if isinstance(b, dict) and b.get("type") == tipo]


def e_revisao(uso):
    entrada = uso.get("input") or {}
    if uso.get("name") == "Skill":
        return (entrada.get("skill") or "").lstrip("/") == "security-review"
    if uso.get("name") == "SlashCommand":
        return (entrada.get("command") or "").split(" ")[0] == "/security-review"
    return False


def mexe_na_pr(uso):
    nome = uso.get("name") or ""
    if nome == "Bash":
        return bool(PR_PELO_GH.search((uso.get("input") or {}).get("command") or ""))
    return nome.endswith(PR_PELO_MCP)


def revisao_por_seguir(linhas):
    """O id da chamada ao /security-review que ficou sem PR depois, ou None.

    Só conta a revisão chamada pelo Claude desde a última mensagem dele, sem um
    sub-agente em fundo por responder."""
    revisao = None
    pedido_dele = False
    pr = {}  # id da chamada que mexe na PR → revisão a que responde
    em_fundo = set()
    acabados = set()
    for d, bruto in linhas:
        if mensagem_humana(d):
            revisao = None
            pedido_dele = bool(PEDIDO_DELE.search(texto_humano(d)))
            continue
        resultado = d.get("toolUseResult")
        if isinstance(resultado, dict) and resultado.get("status") == "async_launched":
            em_fundo.add(resultado.get("agentId"))
        for id_agente in re.findall(r"<task-id>([^<]+)</task-id>", bruto):
            acabados.add(id_agente)
        for uso in blocos(d, "tool_use"):
            if e_revisao(uso):
                revisao = uso.get("id")
            elif revisao and mexe_na_pr(uso):
                pr[uso.get("id")] = revisao
        for res in blocos(d, "tool_result"):
            if res.get("tool_use_id") in pr and not res.get("is_error") and pr[res["tool_use_id"]] == revisao:
                revisao = None
    if pedido_dele or em_fundo - acabados:
        return None
    return revisao


def ler(caminho):
    linhas = []
    with open(caminho, encoding="utf-8", errors="replace") as f:
        for l in f:
            try:
                linhas.append((json.loads(l), l))
            except ValueError:
                pass
    return linhas


def main():
    try:
        entrada = json.load(sys.stdin)
    except ValueError:
        return
    transcript = entrada.get("transcript_path") or ""
    if not transcript.endswith(".jsonl") or not os.path.isfile(transcript):
        return
    revisao = revisao_por_seguir(ler(transcript))
    if not revisao:
        return

    sess = entrada.get("session_id") or os.path.basename(transcript)[: -len(".jsonl")]
    estado = os.path.join(config_dir(), "metodo-estado", f"security-review-{sess}.json")
    try:
        with open(estado) as f:
            avisadas = set(json.load(f))
    except (OSError, ValueError):
        avisadas = set()
    if revisao in avisadas:
        return
    os.makedirs(os.path.dirname(estado), exist_ok=True)
    with open(estado, "w") as f:
        json.dump(sorted(avisadas | {revisao}), f)
    print(json.dumps({"decision": "block", "reason": RAZAO}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as erro:  # um guarda que falha nunca pode prender a sessão
        print(f"continuar-apos-security-review: {erro}", file=sys.stderr)
