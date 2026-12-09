#!/usr/bin/env python3
"""Hook SessionStart (resume) do plugin metodo (spec 062, US4): sugere /metodo:estado
quando a sessão que se retoma estava parada há mais de 4 horas (METODO_ESTADO_HORAS
muda o limite). Lê o `transcript_path` do stdin e compara a data do ficheiro.

Sem transcript, ficheiro em falta ou sessão recente: não escreve nada. Falhar nunca
trava o arranque (sai sempre com 0).

Testes: testar_sugerir_estado.py, ao lado deste ficheiro.
"""
import json
import os
import sys
import time

LIMITE_H = 4.0


def main():
    try:
        entrada = json.load(sys.stdin)
        if entrada.get("source") != "resume":
            return 0
        caminho = entrada.get("transcript_path") or ""
        limite = float(os.environ.get("METODO_ESTADO_HORAS") or LIMITE_H)
        horas = (time.time() - os.path.getmtime(caminho)) / 3600
        if horas <= limite:
            return 0
        texto = (f"Esta sessão estava parada há {int(horas)} h. Diz ao utilizador, numa linha, que "
                 "pode correr /metodo:estado para ver onde ficámos.")
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                                 "additionalContext": texto}}, ensure_ascii=False))
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
