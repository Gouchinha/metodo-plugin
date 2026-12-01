#!/usr/bin/env python3
"""Lançador de todos os hooks do plugin metodo (hooks/hooks.json): `correr.py <script> [args…]`.

Numa sessão aberta pela app o plugin chega duas vezes: pela conta
(`~/.claude/plugins/synced/<conta>/metodo`, `metodo@synced`) e pela instalação do
setup script da nuvem (`metodo@gouchinha`). Os hooks dispararam a dobrar. A regra,
num sítio só: a cópia que não é a sincronizada cede quando existe uma sincronizada
— sai 0 sem escrever nada. No servidor (plugin do marketplace, sem pasta synced)
nada cede.

Senão, executa o script da pasta hooks/ (python ou bash, pelo sufixo) no lugar
deste processo: stdin, argumentos, ambiente, stdout, stderr e código de saída
passam tal e qual. Falhar nunca trava: um erro ao decidir corre o script na mesma.

METODO_CONFIG_DIR força a pasta de config (testes); por omissão $CLAUDE_CONFIG_DIR
ou ~/.claude.

Testes: testar_correr.py, ao lado deste ficheiro.
"""
import glob
import os
import sys

AQUI = os.path.dirname(os.path.realpath(__file__))
RAIZ = os.path.dirname(AQUI)


def pasta_de_config():
    return (os.environ.get("METODO_CONFIG_DIR") or os.environ.get("CLAUDE_CONFIG_DIR")
            or os.path.join(os.path.expanduser("~"), ".claude"))


def e_a_sincronizada(raiz):
    """True se a raiz está debaixo de um diretório `plugins/synced/`."""
    partes = os.path.realpath(raiz).split(os.sep)
    return any(a == "plugins" and b == "synced" for a, b in zip(partes, partes[1:]))


def ha_sincronizada(config):
    padrao = os.path.join(glob.escape(config), "plugins", "synced", "*", "metodo",
                          ".claude-plugin", "plugin.json")
    return bool(glob.glob(padrao))


def deve_ceder(raiz=RAIZ):
    try:
        return not e_a_sincronizada(raiz) and ha_sincronizada(pasta_de_config())
    except Exception:
        return False


def main(argv):
    if not argv:
        print("uso: correr.py <script> [args…]", file=sys.stderr)
        return 2
    if deve_ceder():
        return 0
    script = os.path.join(AQUI, argv[0])
    interprete = "bash" if script.endswith(".sh") else sys.executable or "python3"
    sys.stdout.flush()
    os.execvp(interprete, [interprete, script, *argv[1:]])


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except OSError as e:
        print(f"correr.py: não consegui executar {sys.argv[1:2]}: {e}", file=sys.stderr)
        sys.exit(1)
