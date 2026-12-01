#!/usr/bin/env python3
"""Hook do plugin metodo: guarda do MCP do GitHub (issue #150).

As sessões passaram a ter um MCP do GitHub (`mcp__github__*`, `mcp__Github_MCP__*`:
o prefixo do servidor varia) que entra com a conta inteira do dono e traz
ferramentas destrutivas. Com sessões a correr sozinhas na nuvem, quer-se uma guarda.

PreToolUse: nega, para a sessão e para sub-agentes, estas ferramentas, reconhecidas
por `mcp__<servidor>__<nome>` (pelo FIM do nome) quando o nome do servidor contém
`github` (sem distinguir maiúsculas; um `delete_file` de outro MCP passa):

- `delete_repository`: apagar um repo não se desfaz; é dele, à mão.
- `delete_file`, `create_or_update_file`, `push_files`: escrevem ficheiros no repo
  pela API, por fora do git da sessão, e assim passam ao lado da guarda do push
  (verificação antes do push, spec 033) e da regra «só o Sonnet escreve código».

Tudo o resto do MCP passa (ler, issues, comentários, PRs, labels, criar branch...).

Escape: a variável de ambiente METODO_MCP_GITHUB_LIVRE=1 desliga a guarda; só ele a põe.
Falhar nunca trava: entrada inválida, sem `tool_name` ou exceção, sai 0 sem negar.
Testes: testar_guarda_mcp_github.py, ao lado.
"""
import json
import os
import re
import sys

FERRAMENTA = re.compile(r"^mcp__(?P<servidor>.+)__(?P<nome>delete_repository|delete_file|create_or_update_file|push_files)$")
ESCAPE = "METODO_MCP_GITHUB_LIVRE"
FIM = (f" Se for mesmo para fazer, só ele o pode autorizar: a variável de ambiente {ESCAPE}=1 desliga esta "
       "guarda e só ele a põe.")
RAZOES = {
    "delete_repository": "Apagar um repo não se desfaz: é dele, à mão." + FIM,
}
ESCREVE = ("Esta ferramenta escreve ficheiros no repo pela API, por fora do git da sessão, e assim passa ao "
           "lado da guarda do push (verificação antes do push) e da regra «só o Sonnet escreve código»: "
           "os ficheiros vão por `git commit` e `git push`." + FIM)


def guarda(entrada):
    if os.environ.get(ESCAPE) == "1":
        return
    tool = entrada.get("tool_name")
    if not isinstance(tool, str):
        return
    m = FERRAMENTA.match(tool)
    if not m or "github" not in m.group("servidor").lower():
        return
    razao = RAZOES.get(m.group("nome"), ESCREVE)
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": razao}}, ensure_ascii=False))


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
    except Exception as erro:  # a guarda nunca pode travar uma ferramenta por falhar
        print(f"guarda-mcp-github: {erro}", file=sys.stderr)
