#!/usr/bin/env python3
"""O docs/ideias.md e os anexos dele em docs/ideias/ — spec 019.

    ideias.py orfaos [--apagar] [--corpos ficheiro.json]
    ideias.py validar
    ideias.py hook

`orfaos` lista, um por linha, os ficheiros de docs/ideias/ a que nenhum `.md`
dentro de docs/ (subpastas incluídas) aponta; com `--apagar`, tira-os também
(`git rm`, ou apaga-os se não estão no git). Corre de qualquer pasta do repo.
O /metodo:ideia e o /metodo:fecho chamam-no. Com `--corpos`, os corpos das
issues abertas, de qualquer label (uma lista JSON de textos) também contam como ligações
(spec 040: nas issues, é a issue que liga o anexo).

`validar` aponta as linhas do docs/ideias.md (da raiz do repo) fora do formato
que o ideiasextension lê (`LINHA_IDEIA` e `ANEXOS_NO_FIM` em n8n/ideias.js do
repo dele), o ficheiro todo; sai 1 se houver alguma. É o do /metodo:fecho.

`hook` é o PostToolUse em Write/Edit/MultiEdit: lê o JSON do stdin e, se o
ficheiro editado é um docs/ideias.md, valida só as linhas acrescentadas ou
mudadas desde o HEAD (as antigas fora do formato ficam para o fecho). Com erros, devolve
`decision: block` com o que corrigir — a edição já está feita e não se desfaz;
o block só faz o Claude ler o pedido antes de seguir. Nunca mexe no ficheiro.

Só biblioteca padrão. Testes: testar_ideias.py, ao lado.
"""
import datetime
import difflib
import json
import os
import re
import subprocess
import sys
import urllib.parse


def raiz_do_repo():
    r = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else os.getcwd()


def textos_dos_md(docs):
    for pasta, _, ficheiros in os.walk(docs):
        for nome in ficheiros:
            if nome.endswith(".md"):
                with open(os.path.join(pasta, nome), encoding="utf-8", errors="replace") as f:
                    yield f.read()


def orfaos(raiz, corpos=()):
    """Os nomes dos anexos de docs/ideias/ que nenhum .md de docs/ liga, nem o
    corpo de uma das issues abertas em `corpos` (spec 040)."""
    docs = os.path.join(raiz, "docs")
    pasta = os.path.join(docs, "ideias")
    if not os.path.isdir(pasta):
        return []
    nomes = sorted(n for n in os.listdir(pasta) if os.path.isfile(os.path.join(pasta, n)))
    # Uma ligação pode trazer o nome codificado (`foto%201.webp`).
    textos = [t for texto in [*textos_dos_md(docs), *corpos] for t in (texto, urllib.parse.unquote(texto))]
    # `ideias/a.web` não conta como ligação para `ideias/a.webp`; um ponto final a seguir conta.
    ligado = lambda n: any(re.search(r"ideias/" + re.escape(n) + r"(?![\w-]|\.\w)", t) for t in textos)
    return [n for n in nomes if not ligado(n)]


def apagar(raiz, nomes):
    for nome in nomes:
        caminho = os.path.join("docs", "ideias", nome)
        # -f: um órfão com alterações no índice também sai, e a remoção fica no índice.
        r = subprocess.run(["git", "-C", raiz, "rm", "-q", "-f", "--", caminho], capture_output=True)
        if r.returncode != 0:  # fora do git
            os.remove(os.path.join(raiz, caminho))


LINHA_IDEIA = re.compile(r"^- (~~)?\[(\d{4}-\d{2}-\d{2})\][ \t]*(.*)$")
LIGACAO_ANEXO = r"\[[^\]]+\]\(ideias/[^)\s]+\)"
ANEXOS_NO_FIM = re.compile(rf"\s*\(({LIGACAO_ANEXO}(?:, {LIGACAO_ANEXO})*)\)$")
CONTINUACAO = "é continuação da ideia de cima, que o ideiasextension corta — junta-a a essa linha"
FORMA = "`- [AAAA-MM-DD] texto ([imagem 1](ideias/<nome>), …)`, numa linha só"


def erro_da_linha(linhas, i):
    """O motivo por que a linha i (0-based) está fora do formato, ou None."""
    linha = linhas[i]
    if re.match(r"^[-*] ", linha):
        m = LINHA_IDEIA.match(linha)
        if not m:
            return "não começa por `- [AAAA-MM-DD] `"
        try:
            datetime.date.fromisoformat(m.group(2))
        except ValueError:
            return f"a data {m.group(2)} não existe"
        resto = m.group(3).strip()
        riscada = bool(m.group(1)) or resto.startswith("~~")
        if resto.startswith("~~"):
            resto = resto[2:]
        if riscada:
            resto = re.sub(r"\s*~~$", "", resto)
        fim = ANEXOS_NO_FIM.search(resto)
        if fim:
            resto = resto[:fim.start()]
        if "](ideias/" in resto:
            return "tem anexos fora do parêntese do fim da linha"
        return None
    if linha.strip() and i > 0 and LINHA_IDEIA.match(linhas[i - 1]) and not linha.startswith("#"):
        return CONTINUACAO
    if linha.strip() and linha[0] in " \t":
        j = i - 1
        while j >= 0 and linhas[j].strip() and linhas[j][0] in " \t":
            j -= 1
        if j >= 0 and LINHA_IDEIA.match(linhas[j]):
            return CONTINUACAO
    return None


def erros(texto, novas=None):
    """[(primeira linha, última linha, texto da primeira, motivo)], só das linhas
    (índices) em `novas`, ou de todas. Um bloco de continuação seguido conta uma vez."""
    linhas = texto.split("\n")
    saida = []
    for i, linha in enumerate(linhas):
        if novas is not None and i not in novas:
            continue
        motivo = erro_da_linha(linhas, i)
        if not motivo:
            continue
        if saida and saida[-1][1] == i and saida[-1][3] == motivo == CONTINUACAO:
            saida[-1] = (saida[-1][0], i + 1, saida[-1][2], motivo)
        else:
            saida.append((i + 1, i + 1, linha, motivo))
    return saida


def descrever(lista):
    return "\n".join((f"linha {a}" if a == b else f"linhas {a}–{b}") + f": «{linha}» — {motivo}."
                     for a, b, linha, motivo in lista)


def texto_do_head(caminho):
    """O ficheiro como está no HEAD, ou "" (novo, ou fora do git)."""
    pasta = os.path.dirname(caminho)
    r = subprocess.run(["git", "-C", pasta, "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    if r.returncode != 0:
        return ""
    relativo = os.path.relpath(os.path.realpath(caminho), os.path.realpath(r.stdout.strip()))
    r = subprocess.run(["git", "-C", pasta, "show", f"HEAD:{relativo}"], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ""


def linhas_novas(antes, depois):
    """Os índices das linhas de `depois` acrescentadas ou mudadas em relação a `antes`."""
    novas = set()
    comparacao = difflib.SequenceMatcher(None, antes.split("\n"), depois.split("\n"), autojunk=False)
    for op, _, _, j1, j2 in comparacao.get_opcodes():
        if op in ("insert", "replace"):
            novas.update(range(j1, j2))
    return novas


def hook(entrada):
    try:
        dados = json.loads(entrada)
    except ValueError:
        return 0
    caminho = (dados.get("tool_input") or {}).get("file_path") or ""
    normalizado = caminho.replace("\\", "/")
    if not (normalizado == "docs/ideias.md" or normalizado.endswith("/docs/ideias.md")):
        return 0
    if not os.path.isabs(caminho):
        caminho = os.path.join(dados.get("cwd") or os.getcwd(), caminho)
    try:
        with open(caminho, encoding="utf-8") as f:
            texto = f.read()
    except OSError:
        return 0
    lista = erros(texto, linhas_novas(texto_do_head(caminho), texto))
    if lista:
        razao = (f"{caminho} tem linhas novas que o ideiasextension não vê:\n{descrever(lista)}\n"
                 f"Corrige-as já: cada ideia é {FORMA}. As regras estão na secção "
                 "«Formato do `docs/ideias.md`» do /metodo:ideia.")
        print(json.dumps({"decision": "block", "reason": razao}, ensure_ascii=False))
    return 0


def main(args):
    if args[:1] == ["hook"]:
        return hook(sys.stdin.read())
    if args[:1] == ["validar"]:
        caminho = os.path.join(raiz_do_repo(), "docs", "ideias.md")
        if not os.path.exists(caminho):
            return 0
        with open(caminho, encoding="utf-8") as f:
            lista = erros(f.read())
        if lista:
            print(descrever(lista))
        return 1 if lista else 0
    if args[:1] == ["orfaos"]:
        raiz = raiz_do_repo()
        corpos = []
        if "--corpos" in args:
            # JSON com os corpos de TODAS as issues abertas (qualquer label: uma ideia que
            # subiu a spec perdeu `ideia` e ainda liga os anexos), lidos pelo MCP do GitHub.
            i = args.index("--corpos")
            try:
                with open(args[i + 1], encoding="utf-8") as f:
                    corpos = json.load(f)
            except (IndexError, OSError, ValueError) as e:
                print(f"--corpos: não consegui ler o ficheiro JSON ({e})", file=sys.stderr)
                return 2
            if not isinstance(corpos, list) or not all(isinstance(c, str) for c in corpos):
                print("--corpos: o JSON tem de ser uma lista de textos", file=sys.stderr)
                return 2
            if not corpos and "--apagar" in args:
                print("--corpos vazio com --apagar: recuso, apagava todos os anexos "
                      "(lê as issues abertas todas, página a página)", file=sys.stderr)
                return 2
        nomes = orfaos(raiz, corpos)
        if "--apagar" in args[1:]:
            apagar(raiz, nomes)
        for nome in nomes:
            print(nome)
        return 0
    print("\n".join(l.strip() for l in __doc__.strip().splitlines()[2:5]), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
