#!/usr/bin/env python3
"""O retrato de uma sessão ou de um lançador (spec 062): «onde ficámos?».

    estado.py sessao --dados <ficheiro.json|->
    estado.py lancador --dados <ficheiro.json|->

`sessao` recebe um objeto (titulo, parada_ha_horas, branch, guarda_local [lista de
motivos], pr merged|open|closed|nenhuma, ci verde|vermelha|a correr|desconhecida,
us_feitas, us_total, pergunta_pendente) e imprime uma linha por tema com conteúdo e
«A seguir: …». `lancador` recebe uma lista de filhas (nome, bucket, ultima,
needs_action, pr, ci, lote) e imprime «À tua espera», «A trabalhar» e «Acabadas».

Só lê. Sai 2, com a mensagem em português no stderr, se os dados não valem.
Só biblioteca padrão. Testes: scripts/testar_estado.py.
"""
import argparse
import json
import sys

PRS = ("merged", "open", "closed", "nenhuma")
CIS = ("verde", "vermelha", "a correr", "desconhecida")
BUCKETS = ("working", "blocked", "review_ready", "completed", "failed")
ESPERA = ("blocked", "review_ready", "failed")


class Erro(Exception):
    """Um pedido que não vale (código de saída 2)."""


def _valor(d, campo, validos):
    v = d.get(campo)
    if v is None:
        return None
    if v not in validos:
        raise Erro(f"o campo «{campo}» não vale: {v!r}. Opções: {' | '.join(validos)}")
    return v


def _inteiro(d, campo):
    v = d.get(campo)
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v < 0:
        raise Erro(f"o campo «{campo}» tem de ser um número, 0 ou mais, e está {v!r}")
    return int(v)


def retrato_sessao(d):
    if not isinstance(d, dict):
        raise Erro("os dados têm de ser um objeto JSON (campo: valor)")
    pr, ci = _valor(d, "pr", PRS), _valor(d, "ci", CIS)
    horas, feitas, total = _inteiro(d, "parada_ha_horas"), _inteiro(d, "us_feitas"), _inteiro(d, "us_total")
    guarda = d.get("guarda_local") or []
    if not isinstance(guarda, list):
        raise Erro("o campo «guarda_local» tem de ser uma lista de motivos")
    pergunta = (d.get("pergunta_pendente") or "").strip()
    linhas = []
    if d.get("titulo"):
        linhas.append(f"Sessão: {d['titulo']}" + (f" (parada há {horas} h)" if horas else ""))
    elif horas:
        linhas.append(f"Parada há {horas} h")
    if d.get("branch"):
        linhas.append(f"Branch: {d['branch']}")
    if total:
        linhas.append(f"US: {feitas or 0}/{total} feitas")
    if pr and pr != "nenhuma":
        txt = {"merged": "PR fundida", "open": "PR aberta", "closed": "PR fechada sem fundir"}[pr]
        linhas.append(f"{txt}" + (f", CI {ci}" if ci and pr == "open" else ""))
    elif pr == "nenhuma":
        linhas.append("Sem PR")
    if guarda:
        linhas.append("Por guardar: " + "; ".join(guarda))
    if pergunta:
        linhas.append(f"À tua espera: {pergunta}")
    linhas.append("A seguir: " + _seguinte(pr, ci, guarda, feitas, total, pergunta))
    return "\n".join(linhas)


def _seguinte(pr, ci, guarda, feitas, total, pergunta):
    if pergunta:
        return "responder à pergunta pendente."
    if pr == "open" and ci == "vermelha":
        return "corrigir o CI."
    if guarda:
        return "empurrar ou commitar o que está por guardar."
    if pr == "open" and ci == "verde":
        return "esperar o merge."
    if total and (feitas or 0) < total:
        return "continuar na US seguinte."
    if pr == "merged":
        return "correr /metodo:fecho."
    return "decidir o passo seguinte."


def painel_lancador(filhas):
    if not isinstance(filhas, list):
        raise Erro("os dados têm de ser uma lista de filhas")
    if not filhas:
        return "Sem sessões filhas"
    grupos = {"À tua espera": [], "A trabalhar": [], "Acabadas": []}
    for f in filhas:
        if not isinstance(f, dict) or not f.get("nome"):
            raise Erro("cada filha tem de ser um objeto com «nome»")
        b = _valor(f, "bucket", BUCKETS)
        _valor(f, "pr", PRS), _valor(f, "ci", CIS)
        if f.get("needs_action") or b in ESPERA:
            g = "À tua espera"
        elif b == "completed":
            g = "Acabadas"
        else:
            g = "A trabalhar"
        grupos[g].append(f)
    saida = []
    for g, lista in grupos.items():
        if not lista:
            continue
        saida.append(f"{g} ({len(lista)})")
        for f in sorted(lista, key=lambda f: (f.get("lote") or "", f["nome"])):
            extra = [f.get("needs_action") or f.get("ultima"), f.get("pr") if f.get("pr") not in (None, "nenhuma") else None,
                     f"CI {f['ci']}" if f.get("ci") else None]
            lote = f" [{f['lote']}]" if f.get("lote") else ""
            resto = " — " + "; ".join(x for x in extra if x) if any(extra) else ""
            saida.append(f"- {f['nome']}{lote}{resto}")
    return "\n".join(saida)


def ler(caminho):
    try:
        if caminho == "-":
            return json.load(sys.stdin)
        with open(caminho, encoding="utf-8") as f:
            return json.load(f)
    except OSError as e:
        raise Erro(f"não consegui ler {caminho}: {e.strerror or e}")
    except ValueError as e:
        raise Erro(f"os dados não são JSON válido: {e}")


def main(argv):
    p = argparse.ArgumentParser(prog="estado.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cmd", choices=("sessao", "lancador"))
    p.add_argument("--dados", required=True)
    a = p.parse_args(argv)
    try:
        dados = ler(a.dados)
        print(retrato_sessao(dados) if a.cmd == "sessao" else painel_lancador(dados))
    except Erro as e:
        print(f"estado.py: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
