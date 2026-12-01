#!/usr/bin/env python3
"""O formato das issues do método (spec 040): a `ideia` que se captura (US2) e
os marcadores escondidos que dão idempotência, o `<!-- envio: … -->` da captura
e o `<!-- migrado: … -->` da migração (US7).

É o contrato que as ferramentas de captura (MCP do taskmanager, ideiasextension,
n8n) seguem nos outros repos, e que o scripts/migrar-issues.py usa aqui.

Só biblioteca padrão. Testes: testar_issues.py, ao lado.
"""
import hashlib
import re
import urllib.parse

TITULO_MAX = 80


def titulo(texto):
    """O texto da ideia numa linha, cortado numa fronteira de palavra (com «…»)."""
    t = " ".join(texto.split())
    if len(t) <= TITULO_MAX:
        return t
    corte = t[:TITULO_MAX - 1]
    if t[TITULO_MAX - 1] != " " and " " in corte:
        corte = corte[:corte.rindex(" ")]
    return corte.rstrip() + "…"


def corpo_ideia(texto, data, origem, anexos=(), envio=None):
    """O corpo de uma issue `ideia`: texto completo, data, origem, anexos ligados
    (ficam em docs/ideias/) e, se há `envio`, o marcador que torna o envio idempotente."""
    partes = [texto.strip(), f"- Capturada em: {data}\n- Origem: {origem}"]
    if anexos:
        partes.append("\n".join(
            f"[{rotulo}](../blob/main/docs/ideias/{urllib.parse.quote(nome)})" for rotulo, nome in anexos))
    if envio:
        partes.append(f"<!-- envio: {envio} -->")
    return "\n\n".join(partes) + "\n"


def marcador(corpo, tipo):
    """O valor do marcador `<!-- tipo: valor -->` do corpo, ou None."""
    m = re.search(rf"<!--\s*{re.escape(tipo)}:\s*(.*?)\s*-->", corpo or "")
    return m.group(1) if m else None


def marcador_migrado(repo, ficheiro, hash_):
    return f"<!-- migrado: {repo}/{ficheiro}#{hash_} -->"


def hash_linha(linha):
    """Os 10 primeiros caracteres do sha1 da linha (sem espaços nas pontas)."""
    return hashlib.sha1(linha.strip().encode("utf-8")).hexdigest()[:10]


def anexos_ligados(corpo):
    """Os nomes de ficheiros de docs/ideias/ que o corpo liga."""
    nomes = re.findall(r"\]\((?:\.\./blob/[^/)]+/|/blob/[^/)]+/)?(?:docs/)?ideias/([^)\s]+)\)", corpo or "")
    return {urllib.parse.unquote(n) for n in nomes}
