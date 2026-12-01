#!/usr/bin/env python3
"""Hook do plugin metodo: código e testes saem pelo Sonnet (spec 026, US2).
Ideia dele, 2026-11-24: numa conversa em Opus para docs, a implementação tem
de sair em Sonnet, nem que seja por sub-agente.

PreToolUse de Edit/Write/MultiEdit/NotebookEdit: nega sempre (sem segunda
tentativa que passe) quando o ficheiro é código ou teste e quem edita não é
um modelo `claude-sonnet-*`. Opus, Fable e Haiku contam todos como não-Sonnet.

- Código ou teste: dentro do repo git da sessão (ou de um worktree dele),
  fora de docs/, com uma extensão de EXTENSOES. Markdown, configuração,
  texto, imagens e ficheiros sem extensão passam.
- Quem edita: o sub-agente quando a entrada traz `agent_id` (o transcript em
  `agent_transcript_path`, se vier, senão o `subagents/agent-<agent_id>.jsonl`
  ao lado do da sessão); senão, a sessão (`transcript_path`). O modelo é o
  `message.model` da última mensagem do assistente, por isso apanha um
  /model a meio. Do transcript lê-se SÓ esse campo (e o `isSidechain`, para
  não tomar uma linha de sub-agente pelo fio principal): nem texto, nem
  blocos de pensamento, nem resultados de ferramentas. Sem modelo nos últimos
  16 MB, passa.
- Sem modelo que se leia (sem transcript, sem mensagem do assistente, formato
  desconhecido), passa. Falhar nunca trava.

Ponto de ligação da spec 038, US7: a escolha `modelo-implementacao` manda
nesta guarda (com `o-da-conversa`, deixa passar). Ainda não está ligada:
`modelo_implementacao()` devolve sempre `sonnet`, e é aí que a 038 a liga.

Entrada própria no hooks.json, separada da guarda da spec 004
(seguir-o-metodo.py): cada uma decide por si.
Testes: testar_so_sonnet_implementa.py, ao lado (fixtures/ são transcripts
reais reduzidos ao tipo, ao papel e ao modelo).
"""
import importlib.util
import json
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
EDICOES = ("Edit", "Write", "MultiEdit", "NotebookEdit")
EXTENSOES = {".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".svelte", ".vue", ".sh", ".bash",
             ".sql", ".go", ".rs", ".rb", ".php", ".java", ".kt", ".swift", ".c", ".h", ".cpp",
             ".css", ".scss", ".html", ".ipynb"}
SONNET = "claude-sonnet-"
RAZAO = ("Código e testes saem pelo Sonnet: delega num sub-agente (`Agent` com `model: \"sonnet\"`), "
         "como no `/metodo:us`, ou muda a sessão para Sonnet (`/model`).")
BLOCO = 256 * 1024  # o transcript lê-se de trás para a frente, aos blocos: só interessa o fim
LIMITE = 16 * 1024 * 1024  # sem modelo nos últimos 16 MB, passa: o timeout do hook é 10 s


def modelo_implementacao(entrada):
    """A escolha `modelo-implementacao` (spec 038, US7): `sonnet` ou `o-da-conversa`.
    Por ligar: até a 038 a implementar, vale sempre `sonnet` (a regra da 026)."""
    return "sonnet"


def e_codigo(caminho, cwd):
    """Dentro do repo (ou de um worktree dele), fora de docs/ — o critério da guarda da 004 —
    e com extensão de código."""
    if not caminho or os.path.splitext(caminho)[1].lower() not in EXTENSOES:
        return False
    spec = importlib.util.spec_from_file_location("seguir_o_metodo", os.path.join(AQUI, "seguir-o-metodo.py"))
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo.e_codigo(caminho, cwd)


def transcript_de_quem_edita(entrada):
    sessao = entrada.get("transcript_path") or ""
    agente = entrada.get("agent_id")
    if not agente:
        return sessao
    if entrada.get("agent_transcript_path"):
        return entrada["agent_transcript_path"]
    if not sessao.endswith(".jsonl"):
        return ""
    return os.path.join(sessao[:-len(".jsonl")], "subagents", f"agent-{agente}.jsonl")


def modelo_da_linha(linha, so_principal):
    """O `message.model` de uma mensagem do assistente, ou None. Só esse campo (e, no transcript
    da sessão, o `isSidechain`: uma linha de sub-agente guardada lá não é do fio principal)."""
    try:
        d = json.loads(linha)
    except ValueError:
        return None
    if not isinstance(d, dict) or d.get("type") != "assistant" or not isinstance(d.get("message"), dict):
        return None
    if so_principal and d.get("isSidechain") is True:
        return None
    modelo = d["message"].get("model")
    # «<synthetic>» e afins não vieram do modelo: não contam
    return modelo if isinstance(modelo, str) and modelo.startswith("claude-") else None


def ultimo_modelo(caminho, so_principal):
    """O modelo da última mensagem do assistente no transcript, ou None."""
    with open(caminho, "rb") as f:
        f.seek(0, os.SEEK_END)
        fim = f.tell()
        resto = b""
        lidos = 0
        while fim > 0 and lidos < LIMITE:
            inicio = max(0, fim - BLOCO)
            f.seek(inicio)
            pedaco = f.read(fim - inicio) + resto
            lidos += fim - inicio
            linhas = pedaco.split(b"\n")
            resto = linhas.pop(0) if inicio > 0 else b""  # a primeira pode vir cortada: fica para o bloco seguinte
            for linha in reversed(linhas):
                if b'"assistant"' in linha:
                    modelo = modelo_da_linha(linha.decode("utf-8", errors="replace"), so_principal)
                    if modelo:
                        return modelo
            fim = inicio
    return None


def guarda(entrada):
    if entrada.get("hook_event_name") != "PreToolUse" or entrada.get("tool_name") not in EDICOES:
        return
    if modelo_implementacao(entrada) != "sonnet":
        return
    ferramenta = entrada.get("tool_input") or {}
    caminho = ferramenta.get("file_path") or ferramenta.get("notebook_path")
    if not e_codigo(caminho, entrada.get("cwd") or os.getcwd()):
        return
    transcript = transcript_de_quem_edita(entrada)
    if not transcript.endswith(".jsonl") or not os.path.isfile(transcript):
        return
    modelo = ultimo_modelo(transcript, so_principal=not entrada.get("agent_id"))
    if modelo and not modelo.startswith(SONNET):
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": RAZAO}}, ensure_ascii=False))


def main():
    try:
        entrada = json.load(sys.stdin)
    except ValueError:
        return
    if isinstance(entrada, dict):
        guarda(entrada)


if __name__ == "__main__":
    try:
        main()
    except Exception as erro:  # a guarda nunca pode travar uma edição por falhar
        print(f"so-sonnet-implementa: {erro}", file=sys.stderr)
