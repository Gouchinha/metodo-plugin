#!/usr/bin/env python3
"""A versão de um repo, igual em todos — o «modelo 1a».

    versao.py atual   [pasta]
    versao.py proxima [pasta] [--base origin/main]
    versao.py subir   [pasta] [--base origin/main]

A regra é uma só: a versão sobe DENTRO da PR, o merge dele é o lançamento e a
CI põe a tag (job `tag`). O Claude nunca cria tags nem faz commits de versão na
`main`. O incremento não se pergunta: sai do tipo de mudança.

`atual` imprime a versão que está nos ficheiros: o `version` de cada
`plugins/*/.claude-plugin/plugin.json` (claude-kit) ou, se não houver nenhum, o
do `package.json` (os outros repos). Vários ficheiros com versões diferentes é
erro.

`proxima` olha para os commits `<base>..HEAD` (sem merges) e escolhe o
incremento, a partir da versão que a **base** tem (não a de agora — por isso o
resultado não muda se a versão já foi subida):

  - `!` antes dos `:` do assunto, ou `BREAKING CHANGE` no corpo → maior (X);
  - algum `feat` → do meio (Y);
  - qualquer outro tipo de código (`fix`, `chore`, `refactor`, `test`, `perf`,
    `ci`, `build`, `style`…), ou um commit sem prefixo → o último (Z);
  - só `docs`, ou nenhum commit → não sobe.

Os commits `chore: versão X.Y.Z` (os da própria subida) e os merges não contam.
Imprime só a versão no stdout; o motivo vai para o stderr. Quando não sobe,
imprime a atual e diz porquê.

`subir` escreve a próxima no(s) ficheiro(s) — `plugin.json`, ou `package.json`
e `package-lock.json` quando existirem —, sem commit e sem tag, preservando a
indentação, a ordem e o resto do texto (a troca é textual). É idempotente: se a
versão do HEAD já é maior do que a da base, não faz nada e di-lo (e, se os
commits pedirem mais do que a versão que lá está, avisa, sem mexer).

Quando sobe, `subir` acerta também a linha `# Versão do plugin nesta imagem: X.Y.Z` de
`scripts/nuvem-setup.sh` (se o ficheiro e a linha existirem) e di-lo: é essa linha que, ao mudar no
setup script do ambiente de nuvem, obriga a refazer a imagem com o plugin novo.

`--base` é por omissão `origin/main`. `pasta` é a raiz do repo (por omissão, a
pasta atual).

Só biblioteca padrão. Testes: scripts/testar_versao.py.
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys

VERSAO = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
ASSUNTO = re.compile(r"^(?P<tipo>[A-Za-z]+)(?:\([^)]*\))?(?P<quebra>!)?:\s")
SUBIDA = re.compile(r"^chore(?:\([^)]*\))?:\s+versão\s+\d+\.\d+\.\d+\s*$")
QUEBRA_NO_CORPO = re.compile(r"^BREAKING[ -]CHANGE\b", re.MULTILINE)


class Erro(Exception):
    """Uma recusa com mensagem para quem chamou (código de saída 2)."""


def git(pasta, *args, check=True):
    r = subprocess.run(["git", "-C", pasta, *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise Erro(f"git {' '.join(args)}: {r.stderr.strip() or 'falhou'}")
    return r


def partir(versao):
    m = VERSAO.match(versao or "")
    if not m:
        raise Erro(f"a versão «{versao}» não é X.Y.Z")
    return tuple(int(x) for x in m.groups())


def juntar(partes):
    return ".".join(str(p) for p in partes)


def mais(versao, nivel):
    x, y, z = partir(versao)
    return juntar({"maior": (x + 1, 0, 0), "meio": (x, y + 1, 0), "ultimo": (x, y, z + 1)}[nivel])


def ficheiros_de_versao(pasta):
    """Os ficheiros onde o repo guarda a versão, relativos à pasta."""
    plugins = sorted(os.path.relpath(p, pasta) for p in glob.glob(
        os.path.join(pasta, "plugins", "*", ".claude-plugin", "plugin.json")))
    if plugins:
        return plugins
    if os.path.exists(os.path.join(pasta, "package.json")):
        return ["package.json"]
    raise Erro("sem plugins/*/.claude-plugin/plugin.json nem package.json: não sei onde está a versão")


def versao_do_texto(texto, onde):
    try:
        v = json.loads(texto).get("version")
    except (ValueError, AttributeError):
        raise Erro(f"{onde}: não é JSON") from None
    if not isinstance(v, str):
        raise Erro(f"{onde}: sem `version`")
    partir(v)
    return v


def versao_de(pasta, ficheiros, ref=None):
    """A versão comum dos ficheiros, no disco ou em `ref`; erro se divergirem."""
    versoes = {}
    for f in ficheiros:
        if ref is None:
            with open(os.path.join(pasta, f), encoding="utf-8") as fh:
                texto = fh.read()
        else:
            r = git(pasta, "show", f"{ref}:./{f}", check=False)
            if r.returncode != 0:
                raise Erro(f"{f} não existe em {ref}")
            texto = r.stdout
        versoes[f] = versao_do_texto(texto, f if ref is None else f"{ref}:{f}")
    if len(set(versoes.values())) > 1:
        detalhe = ", ".join(f"{f} {v}" for f, v in versoes.items())
        raise Erro(f"as versões não são iguais ({detalhe})")
    return next(iter(versoes.values()))


def commits(pasta, base):
    """[(assunto, corpo)] de `base..HEAD`, sem merges."""
    if git(pasta, "rev-parse", "--verify", "--quiet", f"{base}^{{commit}}", check=False).returncode != 0:
        raise Erro(f"a base «{base}» não existe (faz `git fetch`, ou passa --base)")
    saida = git(pasta, "log", "--no-merges", "--format=%s%x1f%b%x1e", f"{base}..HEAD").stdout
    pares = []
    for bloco in saida.split("\x1e"):
        if not bloco.strip():
            continue
        assunto, _, corpo = bloco.strip("\n").partition("\x1f")
        pares.append((assunto.strip(), corpo))
    return pares


def nivel(pares):
    """(nivel | None, motivo). Puro: só olha para os assuntos e corpos."""
    quebra = feat = codigo = 0
    docs = 0
    for assunto, corpo in pares:
        if SUBIDA.match(assunto):
            continue
        m = ASSUNTO.match(assunto)
        if m and m.group("quebra") or QUEBRA_NO_CORPO.search(corpo or ""):
            quebra += 1
        tipo = m.group("tipo").lower() if m else None
        if tipo == "docs":
            docs += 1
        elif tipo == "feat":
            feat += 1
        else:
            codigo += 1
    if quebra:
        return "maior", f"{quebra} commit(s) com mudança que parte (`!` ou BREAKING CHANGE)"
    if feat:
        return "meio", f"{feat} feat"
    if codigo:
        return "ultimo", f"{codigo} commit(s) de código sem feat"
    if docs:
        return None, f"só docs ({docs} commit(s)): não sobe"
    return None, "sem commits novos desde a base: não sobe"


def calcular(pasta, base):
    """(atual, proxima, motivo, base_versao). `proxima == atual` quando não sobe."""
    ficheiros = ficheiros_de_versao(pasta)
    atual = versao_de(pasta, ficheiros)
    da_base = versao_de(pasta, ficheiros, ref=base)
    lvl, motivo = nivel(commits(pasta, base))
    alvo = mais(da_base, lvl) if lvl else da_base
    if partir(atual) > partir(da_base):
        aviso = ""
        if partir(alvo) > partir(atual):
            aviso = f" (atenção: os commits pedem {alvo}; não se mexe, sobe-se à mão se for preciso)"
        return atual, atual, f"a versão já está subida ({da_base} → {atual}){aviso}", da_base, ficheiros
    return atual, alvo, motivo, da_base, ficheiros


def trocar(texto, antigo, novo, depois_de=None):
    """Troca o primeiro `"version": "<antigo>"` (a partir de `depois_de`, um regex)."""
    inicio = 0
    if depois_de:
        m = re.search(depois_de, texto, re.MULTILINE)
        if not m:
            return texto
        inicio = m.end()
    padrao = re.compile(r'("version"\s*:\s*")' + re.escape(antigo) + '"')
    m = padrao.search(texto, inicio)
    if not m:
        return texto
    return texto[:m.start()] + m.group(1) + novo + '"' + texto[m.end():]


def escrever(pasta, ficheiro, novo):
    caminho = os.path.join(pasta, ficheiro)
    with open(caminho, encoding="utf-8", newline="") as f:
        texto = f.read()
    antigo = versao_do_texto(texto, ficheiro)
    if ficheiro.endswith("package-lock.json"):
        # o `version` de cima e o de `packages[""]`, que é o do próprio projeto
        resultado = trocar(texto, antigo, novo)
        resultado = trocar(resultado, antigo, novo, depois_de=r'"packages"\s*:\s*\{\s*"":\s*\{')
    else:
        resultado = trocar(texto, antigo, novo)
    if resultado != texto:
        with open(caminho, "w", encoding="utf-8", newline="") as f:
            f.write(resultado)
    return resultado != texto


SETUP_NUVEM = os.path.join("scripts", "nuvem-setup.sh")
LINHA_DA_IMAGEM = re.compile(r"^(# Versão do plugin nesta imagem: )\d+\.\d+\.\d+", re.MULTILINE)


def acertar_setup_da_nuvem(pasta, novo):
    """Põe `novo` na linha da versão de scripts/nuvem-setup.sh. True se mudou o ficheiro, None se não
    há ficheiro ou linha (nada a fazer)."""
    caminho = os.path.join(pasta, SETUP_NUVEM)
    if not os.path.isfile(caminho):
        return None
    with open(caminho, encoding="utf-8", newline="") as f:
        texto = f.read()
    if not LINHA_DA_IMAGEM.search(texto):
        return None
    resultado = LINHA_DA_IMAGEM.sub(lambda m: m.group(1) + novo, texto, count=1)
    if resultado == texto:
        return False
    with open(caminho, "w", encoding="utf-8", newline="") as f:
        f.write(resultado)
    return True


def cmd_atual(a):
    pasta = a.pasta
    print(versao_de(pasta, ficheiros_de_versao(pasta)))
    return 0


def cmd_proxima(a):
    atual, proxima, motivo, _, _ = calcular(a.pasta, a.base)
    print(proxima)
    print(f"{'sobe' if proxima != atual else 'não sobe'}: {motivo}", file=sys.stderr)
    return 0


def cmd_subir(a):
    pasta = a.pasta
    atual, proxima, motivo, da_base, ficheiros = calcular(pasta, a.base)
    if proxima == atual:
        print(f"{atual}: nada a fazer — {motivo}")
        return 0
    todos = list(ficheiros)
    lock = os.path.join(pasta, "package-lock.json")
    if ficheiros == ["package.json"] and os.path.exists(lock):
        todos.append("package-lock.json")
    tocados = [f for f in todos if escrever(pasta, f, proxima)]
    imagem = acertar_setup_da_nuvem(pasta, proxima)
    if imagem:
        tocados.append(SETUP_NUVEM)
    print(f"{da_base} → {proxima} ({motivo}); escrevi {', '.join(tocados) or 'nada'}. Sem commit e sem tag: "
          f"o commit é `chore: versão {proxima}`.")
    if imagem:
        print(f"{SETUP_NUVEM}: a linha «Versão do plugin nesta imagem» passou a {proxima}; depois do merge, "
              "colar o ficheiro no setup script do ambiente de nuvem refaz a imagem.")
    return 0


def main(argv):
    p = argparse.ArgumentParser(prog="versao.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for nome in ("atual", "proxima", "subir"):
        s = sub.add_parser(nome)
        s.add_argument("pasta", nargs="?", default=".")
        if nome != "atual":
            s.add_argument("--base", default="origin/main")
    a = p.parse_args(argv)
    try:
        return {"atual": cmd_atual, "proxima": cmd_proxima, "subir": cmd_subir}[a.cmd](a)
    except Erro as e:
        print(f"versao.py: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
