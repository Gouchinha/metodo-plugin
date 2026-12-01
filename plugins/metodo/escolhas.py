#!/usr/bin/env python3
"""As escolhas do método — spec 038.

    escolhas.py catalogo
    escolhas.py validar <chave> <valor>
    escolhas.py valor <chave> [--sessao chave=valor ...]
    escolhas.py linha <chave> [--sessao chave=valor ...]
    escolhas.py ambiente [--motivo <motivo>] [--sessao chave=valor ...]
    escolhas.py efetivo <chave> [--sessao chave=valor ...]
    escolhas.py guarda-modelo [--sessao chave=valor ...]
    escolhas.py listar [--sessao chave=valor ...]
    escolhas.py faltam <chave> ... [--sessao chave=valor ...]
    escolhas.py guardar <chave> <valor> (--repo | --global [--kit <pasta>] | --so-sessao) [--porque texto]
                  [--sessao chave=valor ...]

`valor` imprime `<valor> (<origem>)`, pela ordem: sessão (`--sessao`),
variável `METODO_<CHAVE>`, `docs/escolhas.md` do repo, `escolhas.md` do plugin
(ao lado deste script). Sem valor em nenhum: imprime `nenhum` e sai com 3.
`linha` dá a frase de uma linha que a sessão diz quando uma escolha decide
algo («Runners: servidor, do repo»). `faltam` lista, uma linha por chave sem valor (opções com a sugestão primeiro),
para uma só ronda de perguntas; sem nenhuma em falta não imprime nada.
`ambiente` (US5) decide onde corre uma sessão: um motivo fixo da spec 035
(`--motivo docker|servidor|sem-nuvem`) manda sempre e dá servidor sem
sequer ler a escolha; `sem-nuvem` é de quando o `list_environments` não tem nenhum ambiente
chamado exatamente `nuvem` (um só serve todos os repos); sem motivo vale a escolha `ambiente`; sem valor, o «na
dúvida, nuvem» da 035. Imprime a frase que a sessão diz.
`efetivo` (US7, US8) é o `valor` que nunca fica sem resposta: sem valor em
nenhum sítio diz o que a skill faz hoje (`sem_valor` do catálogo), porque o
global não traz valores de fábrica. `guarda-modelo` é o que a guarda da spec 026
consulta antes de negar código fora do Sonnet: sai 0 com a guarda ativa
(`sonnet` ou sem valor) e 4 com ela desligada (`o-da-conversa`); um valor
inválido sai 2 e nunca desliga a guarda.
`listar` mostra chave, valor e origem das escolhas neste repo; um valor inválido
aparece na linha dele e a saída é 2. `guardar` valida e escreve a linha com
data (substitui a anterior da chave, não duplica) em `docs/escolhas.md` do repo
(`--repo`) ou no `escolhas.md` do plugin (`--global`; `--kit` aponta o clone
do claude-kit onde escrever, para quando a sessão está noutro repo).
`guardar --so-sessao` (spec 042 US1, só `modo` e `merge`: entrada com `"sessao": True`
no catálogo) valida e não escreve nada: imprime o `--sessao chave=valor` que a
sessão passa a usar nas chamadas que leem valores. Nas outras chaves sai 2, e
com `--kit` ou `--porque` também (nada se escreve). O `guardar` aceita e ignora
pares `--sessao chave=valor`, para não rebentar quando a sessão os junta a todas
as chamadas. Em `faltam`,
as linhas dessas duas chaves levam o sufixo «guardar: só esta sessão (sugerida)
| repo | global».
Os ficheiros têm uma linha por escolha:
`- <chave>: <valor>` e, opcional, ` — <data>, <porquê>`.

O catálogo diz que escolhas existem, com as opções (fechadas), a sugestão do
Claude e quem as lê. Uma escolha nova entra só aqui (CATALOGO). Um valor fora
das opções é erro (código 2) com a lista das válidas: não se adivinha o que
ele quis.

Só biblioteca padrão. Testes: scripts/testar_escolhas.py.
"""
import argparse
import datetime
import os
import re
import subprocess
import sys

# chave -> nome (para a linha da sessão), opções, sugestão, quando a sugestão
# muda, quem lê, e o que vale sem valor em nenhum sítio (`sem_valor`). A sugestão aparece como primeira opção da pergunta.
CATALOGO = {
    "ambiente": {
        "nome": "Ambiente",
        "opcoes": ["servidor", "nuvem"],
        "sugestao": "nuvem",
        "muda": "servidor quando o item precisa do Docker ou do servidor (previews já não obrigam: ver a escolha preview)",
        "le": "skill lancador (spec 035)",
        "sem_valor": "nuvem (sem valor: na dúvida, nuvem)",
    },
    "preview": {
        "nome": "Preview",
        "opcoes": ["sim", "nao"],
        "sugestao": "sim",
        "muda": "nao quando o repo não declara previews (previews.json) ou a PR não mexe em nada que se veja",
        "le": "skill lancador (a PR final leva a label `preview`) e `escolhas.py efetivo preview`",
        "sem_valor": "sim em repos com previews declarados (previews.json), nao nos outros",
        "rotulos": {"nao": "não"},
    },
    "runners": {
        "nome": "Runners",
        "opcoes": ["cascata", "servidor"],
        "sugestao": "cascata",
        "muda": "servidor quando os testes do repo precisam do Docker do servidor",
        "le": "runners/worker.mjs (spec 024)",
        "sem_valor": "cascata (sem valor: a cascata da 024)",
    },
    "modelo-implementacao": {
        "nome": "Modelo da implementação",
        "opcoes": ["sonnet", "o-da-conversa"],
        "sugestao": "sonnet",
        "muda": "o-da-conversa só quando ele quer o modelo da conversa a escrever código",
        "le": "guarda da spec 026 (hooks/so-sonnet-implementa.py, via guarda-modelo)",
        "sem_valor": "sonnet (sem valor: a regra da 026)",
        "rotulos": {"o-da-conversa": "o da conversa"},
    },
    "pr": {
        "nome": "Estratégia de PR",
        "opcoes": ["por-feature", "unica"],
        "sugestao": "por-feature",
        "muda": "unica quando as features do lote são pequenas e dependem umas das outras (spec 037)",
        "le": "skill lancador",
        "sem_valor": "por-feature (sem valor: como hoje)",
    },
    "modo": {
        "nome": "Modo",
        "opcoes": ["ciclo", "seguido"],
        "sugestao": "ciclo",
        "muda": "seguido quando a ideia é pequena e clara",
        "le": "skills /metodo:ideia, /metodo:pr e /metodo:lancador (spec 042)",
        "sem_valor": "ciclo (sem valor: como hoje)",
        "sessao": True,
    },
    "merge": {
        "nome": "Merge",
        "opcoes": ["dele", "automatico"],
        "sugestao": "dele",
        "muda": "automatico com modo seguido",
        "le": "skills /metodo:ideia, /metodo:pr e /metodo:lancador (spec 042)",
        "sem_valor": "dele (sem valor: como hoje)",
        "rotulos": {"automatico": "automático"},
        "sessao": True,
    },
    "ronda": {
        "nome": "Ronda",
        "opcoes": ["perguntar", "nao", "sim"],
        "sugestao": "perguntar",
        "muda": "nao quando as specs novas não vão para a ronda noturna; sim quando vão sempre",
        "le": "skills /metodo:ideia (ponto «Ronda noturna»), /metodo:ronda e /metodo:lancador",
        "sem_valor": "perguntar (sem valor: a skill ideia pergunta em cada spec, como hoje)",
        "rotulos": {"nao": "não"},
    },
}


# Os motivos fixos da spec 035 que mandam uma sessão para o servidor. Não são
# escolha: uma sessão na nuvem não os teria. `sem-nuvem`: não há nenhum ambiente chamado `nuvem`.
# Os previews já não são motivo: a PR com a label `preview` é apanhada pelo servidor, venha de onde vier.
MOTIVOS_AMBIENTE = ["docker", "servidor", "sem-nuvem"]


class Erro(Exception):
    """Uma recusa com mensagem para quem chamou (código de saída 2)."""


def validar(chave, valor):
    if chave not in CATALOGO:
        raise Erro(f"escolha desconhecida «{chave}». As que existem: {', '.join(CATALOGO)}")
    opcoes = CATALOGO[chave]["opcoes"]
    if valor not in opcoes:
        raise Erro(f"«{valor}» não é uma opção de {chave}. Opções válidas: {' | '.join(opcoes)}")


def catalogo():
    for chave, c in CATALOGO.items():
        print(f"{chave}: {' | '.join(c['opcoes'])} — sugestão: {c['sugestao']}")
        print(f"  muda: {c['muda']}")
        print(f"  lê: {c['le']}")


LINHA = re.compile(r"^- ([a-z][a-z-]*): (\S+)(?: — .*)?$")
AQUI = os.path.dirname(os.path.abspath(__file__))


def raiz_do_repo():
    r = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else os.getcwd()


def ler_ficheiro(caminho, chave):
    """O valor de `chave` no ficheiro, ou None. Linhas fora do formato não contam."""
    try:
        with open(caminho, encoding="utf-8") as f:
            for linha in f:
                m = LINHA.match(linha.rstrip())
                if m and m.group(1) == chave:
                    return m.group(2)
    except FileNotFoundError:
        pass
    return None


def variavel(chave):
    return "METODO_" + chave.upper().replace("-", "_")


def sessao_de(pares):
    d = {}
    for p in pares or []:
        k, sep, v = p.partition("=")
        if not sep:
            raise Erro(f"--sessao quer chave=valor, recebi «{p}»")
        d[k] = v
    return d


def resolver(chave, sessao):
    """(valor, origem, detalhe) ou (None, "nenhum", ""). Valida o valor que manda."""
    validar_chave(chave)
    camadas = [
        ("sessão", "--sessao", sessao.get(chave)),
        ("variável", variavel(chave), os.environ.get(variavel(chave)) or None),
        ("repo", "docs/escolhas.md", ler_ficheiro(os.path.join(raiz_do_repo(), "docs", "escolhas.md"), chave)),
        ("global", "escolhas.md do plugin", ler_ficheiro(os.path.join(AQUI, "escolhas.md"), chave)),
    ]
    for origem, onde, valor in camadas:
        if valor is not None:
            try:
                validar(chave, valor)
            except Erro as e:
                raise Erro(f"{onde}: {e}")
            return valor, origem, variavel(chave) if origem == "variável" else ""
    return None, "nenhum", ""


def validar_chave(chave):
    if chave not in CATALOGO:
        raise Erro(f"escolha desconhecida «{chave}». As que existem: {', '.join(CATALOGO)}")


def cmd_valor(a):
    valor, origem, _ = resolver(a.chave, sessao_de(a.sessao))
    if valor is None:
        print("nenhum")
        return 3
    print(f"{valor} ({origem})")
    return 0


def cmd_linha(a):
    valor, origem, detalhe = resolver(a.chave, sessao_de(a.sessao))
    nome = CATALOGO[a.chave]["nome"]
    valor = CATALOGO[a.chave].get("rotulos", {}).get(valor, valor)
    if valor is None:
        print(f"{nome}: sem valor")
        return 3
    de = {"sessão": "da sessão", "variável": f"da variável {detalhe}", "repo": "do repo", "global": "do global"}[origem]
    print(f"{nome}: {valor}, {de}")
    return 0


def cmd_ambiente(a):
    if a.motivo is not None:
        if a.motivo not in MOTIVOS_AMBIENTE:
            raise Erro(f"«{a.motivo}» não é um motivo fixo da 035. Motivos: {' | '.join(MOTIVOS_AMBIENTE)}")
        print(f"{CATALOGO['ambiente']['nome']}: servidor (motivo fixo: {a.motivo})")
        return 0
    valor, _, _ = resolver("ambiente", sessao_de(a.sessao))
    if valor is None:
        print(f"{CATALOGO['ambiente']['nome']}: {CATALOGO['ambiente']['sugestao']} (sem escolha: na dúvida, nuvem)")
        return 0
    return cmd_linha(argparse.Namespace(chave="ambiente", sessao=a.sessao))


def cmd_efetivo(a):
    valor, origem, _ = resolver(a.chave, sessao_de(a.sessao))
    print(f"{valor} ({origem})" if valor is not None else CATALOGO[a.chave]["sem_valor"])
    return 0


def cmd_guarda_modelo(a):
    chave = "modelo-implementacao"
    valor, _, _ = resolver(chave, sessao_de(a.sessao))
    if valor is None:
        print(f"{CATALOGO[chave]['nome']}: {CATALOGO[chave]['sem_valor']}")
        return 0
    cmd_linha(argparse.Namespace(chave=chave, sessao=a.sessao))
    return 4 if valor == "o-da-conversa" else 0


def cmd_faltam(a):
    sessao = sessao_de(a.sessao)
    for chave in a.chaves:
        valor, _, _ = resolver(chave, sessao)
        if valor is None:
            c = CATALOGO[chave]
            ordem = [c["sugestao"]] + [o for o in c["opcoes"] if o != c["sugestao"]]
            extra = "; guardar: só esta sessão (sugerida) | repo | global" if c.get("sessao") else ""
            print(f"{chave}: {' | '.join(ordem)} — sugestão: {c['sugestao']}; {c['muda']}{extra}")
    return 0


def cmd_guardar(a):
    validar(a.chave, a.valor)
    if a.so_sessao:
        if a.kit or a.porque:
            raise Erro("--so-sessao não escreve nada: não leva --kit nem --porque")
        if not CATALOGO[a.chave].get("sessao"):
            raise Erro(f"«{a.chave}» só se guarda no repo ou no global (--repo | --global), não só nesta sessão")
        print(f"só esta sessão (nada escrito): --sessao {a.chave}={a.valor}")
        return 0
    if a.repo:
        caminho = os.path.join(raiz_do_repo(), "docs", "escolhas.md")
    else:
        caminho = os.path.join(a.kit or AQUI, *(["plugins", "metodo"] if a.kit else []), "escolhas.md")
    linha = f"- {a.chave}: {a.valor} — {datetime.date.today().isoformat()}" + (f", {a.porque}" if a.porque else "")
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    texto = ""
    if os.path.exists(caminho):
        with open(caminho, encoding="utf-8") as f:
            texto = f.read()
    linhas = texto.splitlines()
    mesma = [i for i, l in enumerate(linhas) if (m := LINHA.match(l)) and m.group(1) == a.chave]
    if mesma:
        linhas[mesma[0]] = linha
        for i in reversed(mesma[1:]):
            del linhas[i]
    else:
        linhas.append(linha)
    with open(caminho, "w", encoding="utf-8") as f:
        f.write("\n".join(linhas) + "\n")
    print(f"guardado em {caminho}: {linha}")
    tapa = os.environ.get(variavel(a.chave))
    if tapa and tapa != a.valor:
        print(f"aviso: a variável {variavel(a.chave)} continua a mandar neste ambiente ({tapa})")
    return 0


def cmd_listar(a):
    sessao = sessao_de(a.sessao)
    erro = False
    print(f"{'escolha':<22}{'valor':<16}origem")
    for chave in CATALOGO:
        try:
            valor, origem, _ = resolver(chave, sessao)
            col = (valor or "—", origem)
        except Erro as e:
            erro = True
            col = ("inválido", str(e))
        nota = "  (só repo e global contam: o Worker não vê variáveis nem sessões)" if chave == "runners" else ""
        print(f"{chave:<22}{col[0]:<16}{col[1]}{nota}")
    return 2 if erro else 0


def main(argv):
    p = argparse.ArgumentParser(prog="escolhas.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("catalogo")
    v = sub.add_parser("validar")
    v.add_argument("chave")
    v.add_argument("valor")
    for nome in ("valor", "linha"):
        s = sub.add_parser(nome)
        s.add_argument("chave")
        s.add_argument("--sessao", action="append", metavar="chave=valor")
    am = sub.add_parser("ambiente")
    am.add_argument("--motivo", metavar="|".join(MOTIVOS_AMBIENTE))
    am.add_argument("--sessao", action="append", metavar="chave=valor")
    ef = sub.add_parser("efetivo")
    ef.add_argument("chave")
    ef.add_argument("--sessao", action="append", metavar="chave=valor")
    gm = sub.add_parser("guarda-modelo")
    gm.add_argument("--sessao", action="append", metavar="chave=valor")
    f = sub.add_parser("faltam")
    f.add_argument("chaves", nargs="+")
    f.add_argument("--sessao", action="append", metavar="chave=valor")
    li = sub.add_parser("listar")
    li.add_argument("--sessao", action="append", metavar="chave=valor")
    g = sub.add_parser("guardar")
    g.add_argument("chave")
    g.add_argument("valor")
    onde = g.add_mutually_exclusive_group(required=True)
    onde.add_argument("--repo", action="store_true")
    onde.add_argument("--global", dest="glob", action="store_true")
    onde.add_argument("--so-sessao", dest="so_sessao", action="store_true")
    g.add_argument("--sessao", action="append", metavar="chave=valor")  # aceite e ignorado: vem das outras chamadas
    g.add_argument("--kit", metavar="pasta")
    g.add_argument("--porque")
    a = p.parse_args(argv)
    try:
        if a.cmd == "catalogo":
            catalogo()
        elif a.cmd == "validar":
            validar(a.chave, a.valor)
        elif a.cmd == "valor":
            return cmd_valor(a)
        elif a.cmd == "linha":
            return cmd_linha(a)
        elif a.cmd == "ambiente":
            return cmd_ambiente(a)
        elif a.cmd == "efetivo":
            return cmd_efetivo(a)
        elif a.cmd == "guarda-modelo":
            return cmd_guarda_modelo(a)
        elif a.cmd == "faltam":
            return cmd_faltam(a)
        elif a.cmd == "listar":
            return cmd_listar(a)
        elif a.cmd == "guardar":
            return cmd_guardar(a)
    except Erro as e:
        print(f"escolhas.py: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
