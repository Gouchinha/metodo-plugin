#!/usr/bin/env python3
"""Hook PreToolUse (mcp__claude-code-remote__create_session) do plugin metodo:
avisa quem lança uma sessão para o servidor da folga da máquina — spec 032, US1.

Um coordenador que lança sessões com `create_session` sem passar pelo
`/metodo:lancador` não vê a linha da folga nem o teto da spec 033. Aqui deixa
sempre passar a chamada e acrescenta ao contexto o load (1 min) e os núcleos;
com o load acima do dobro dos núcleos, avisa. Lembra o teto de sessões no
servidor, mas não as conta (isso pede o MCP, que um hook não tem).

Só escreve quando corre no servidor (onde o /proc/loadavg é o do servidor) e a
sessão vai para o servidor: `environment_id` omitido (herda o ambiente `bridge`
de quem chama) ou um que não esteja em METODO_AMBIENTES_NUVEM (ids separados
por vírgulas; um hook não consegue perguntar à API que ambiente é; o ambiente
da nuvem é um só, chamado `nuvem`, por isso basta o id dele). Um lançador que
corre na nuvem também fica calado: o load do contentor não é o do servidor, e
ele conta as sessões do servidor pelo `list_sessions` (a linha da folga do
lançador não tem load nem fila), com o teto de 5. Sem conseguir ler o load,
não escreve nada.

Variáveis (para os testes e para a máquina): METODO_LOADAVG, METODO_NUCLEOS,
METODO_AMBIENTES_NUVEM. Falhar nunca trava a sessão.
Testes: testar_aviso_ao_lancar.py, ao lado.
"""
import json
import os
import sys

# Constantes da spec 033 (US4): mudam-se aqui, num sítio só, quando a 033 mudar.
FATOR_LOAD = 2   # o load avisa acima de FATOR_LOAD × núcleos
TETO_SESSOES = 5  # sessões no servidor a trabalhar (`working`)


def virgula(numero):
    return f"{numero:.1f}".replace(".", ",")


def main():
    entrada = json.load(sys.stdin)
    if entrada.get("tool_name") != "mcp__claude-code-remote__create_session":
        return
    if os.environ.get("CLAUDE_CODE_REMOTE") == "true":
        return  # contentor da nuvem: o load não é o do servidor
    ambiente = (entrada.get("tool_input") or {}).get("environment_id")
    nuvem = [a.strip() for a in os.environ.get("METODO_AMBIENTES_NUVEM", "").split(",") if a.strip()]
    if ambiente and ambiente in nuvem:
        return
    try:
        with open(os.environ.get("METODO_LOADAVG", "/proc/loadavg"), encoding="utf-8") as f:
            load = float(f.read().split()[0])
        nucleos = int(os.environ.get("METODO_NUCLEOS") or os.cpu_count() or 0)
    except (OSError, ValueError, IndexError):
        return
    if nucleos < 1:
        return
    texto = f"servidor: load {virgula(load)} em {nucleos} núcleos"
    if load > FATOR_LOAD * nucleos:
        texto = (f"servidor: load {virgula(load)} — acima do dobro dos núcleos (spec 033), "
                 f"{nucleos} núcleos")
    texto += (f" · teto: {TETO_SESSOES} sessões no servidor a trabalhar (spec 033; conta-as com "
              f"list_sessions, mine: true, ambiente bridge, working). O load não trava o "
              f"lançamento: quem segura o CPU é a fila de verificação.")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                             "additionalContext": texto}}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001 — um hook partido nunca trava a sessão
        pass
    sys.exit(0)
