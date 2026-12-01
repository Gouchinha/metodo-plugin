#!/usr/bin/env python3
"""Gastos do Claude Code, a partir dos registos das sessões. Pedido dele,
2026-10-08: ver no fecho quanto custou a sessão, ser avisado a meio quando
fica cara, e um relatório completo quando pedir.

O peso de cada chamada é o custo-equivalente a preços da API — não o que se
paga no plano Max, mas a proporção entre sessões, repos e modelos é a que pesa
nos limites. Fica ~10% abaixo do que o próprio Claude Code regista (o
cost-state). Desde a spec 009 mostra-se em % do plano (janela de 5h e semana):
o que cabe em cada limite calibra-se com as vezes em que ele lhe bateu e com os
valores do /usage que ele der (`calibrar`), e o $ fica entre parênteses.

O relatório separa as voltas de hook (spec 004): mensagens do modelo que só
existem por causa de um hook — mudar o título, repetir uma chamada que um
PreToolUse negou, continuar depois de um Stop que bloqueou.

Uso:
  gastos.py sessao [session_id]   resumo curto para o fecho (sem id: a atual)
  gastos.py relatorio             últimos 7 e 30 dias
  gastos.py calibrar 5h 40% semana 22% [reset ter 9h]
                                  a % que o /usage mostra agora (spec 009)

Testes: testar_gastos.py, ao lado deste ficheiro.
"""
import collections
import datetime as dt
import glob
import json
import os
import re
import statistics
import sys
from zoneinfo import ZoneInfo

# $/MTok: input, output, leitura de cache. Escrita em cache: 1.25× o input
# (5 min) ou 2× (1 h). Modelo novo: acrescentar aqui; até lá fica assinalado.
PRECOS = {
    "claude-opus-5-5": (4.0, 20.0, 0.20),
    "claude-opus-5": (5.0, 25.0, 0.50),
    "claude-fable-5-1": (10.0, 50.0, 0.25),
    "claude-fable-5": (10.0, 50.0, 1.00),
    "claude-sonnet-5": (2.0, 10.0, 0.20),
    "claude-sonnet-5-5": (2.0, 10.0, 0.20),  # sem preço publicado: o do Sonnet 5
    "claude-haiku-4-5": (1.0, 5.0, 0.10),
}
AVISO_CONTEXTO = (500_000, 800_000)
AVISO_CUSTO = (2, 4)  # múltiplos da sessão típica
AVISO_PCT_5H = (25, 50)  # % do limite de 5h que a sessão, sozinha, já gastou (spec 009)
MIN_SESSOES_REPO = 3
REFAZER_MINUTOS = 10  # um refazer da cache que demore mais do que isto conta como morto
JANELA_DIAS = 30
# voltas de hook (spec 004): o que custa um hook é a volta extra que faz o modelo dar
FERRAMENTAS_TITULO = {"mcp__claude-code-remote__set_session_title", "mcp__claude-code-remote__get_session"}
NEGADA_POR_HOOK = re.compile(r"^\s*(?:Error:\s*)?PreToolUse:\S+ hook error\b")
TIPOS_HOOK = ("título", "chamada negada", "paragem bloqueada")
# limites do plano (spec 009): o que cabe em cada um calibra-se com as vezes em
# que ele lhe bateu e com a % que o /usage mostra
LIMITES = {"five_hour": "5h", "seven_day": "semana"}
DURACAO = {"5h": dt.timedelta(hours=5), "semana": dt.timedelta(days=7)}
PONTOS_MEDIANA = 5
FUSO = ZoneInfo("Europe/Lisbon")  # o do /usage dele, para o "reset ter 9h"
DIAS_SEMANA = ("seg", "ter", "qua", "qui", "sex", "sab", "dom")
NOTA = ("Valores a preços da API — não é o que pagas no plano, mas é a proporção "
        "que pesa nos limites; a % real do plano vê-se no /usage.")


def config_dir():
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")


def caminho_cache(config):
    return os.path.join(config, "metodo-gastos", "tipicas.json")


def caminho_calibracao(config):
    return os.path.join(config, "metodo-gastos", "calibracao.json")


def agora():
    fixo = os.environ.get("METODO_GASTOS_AGORA")
    return dt.datetime.fromisoformat(fixo) if fixo else dt.datetime.now(dt.timezone.utc)


def custo(model, u):
    p = PRECOS.get(re.sub(r"-\d{8}$", "", model))  # claude-haiku-4-5-20251001 → claude-haiku-4-5
    if not p:
        return None
    pin, pout, pler = p
    cc = u.get("cache_creation") or {}
    w5, w1 = cc.get("ephemeral_5m_input_tokens"), cc.get("ephemeral_1h_input_tokens")
    if w5 is None and w1 is None:
        w5, w1 = u.get("cache_creation_input_tokens", 0), 0
    return {
        "input": u.get("input_tokens", 0) * pin / 1e6,
        "escrita cache": ((w5 or 0) * 1.25 + (w1 or 0) * 2) * pin / 1e6,
        "leitura cache": u.get("cache_read_input_tokens", 0) * pler / 1e6,
        "output": u.get("output_tokens", 0) * pout / 1e6,
    }


def _quando(texto):
    try:
        return dt.datetime.fromisoformat(texto.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None


def _mensagem_humana(d):
    """Uma mensagem dele (não um resultado de ferramenta nem texto injetado)."""
    if d.get("type") != "user" or d.get("isMeta"):
        return False
    conteudo = (d.get("message") or {}).get("content")
    if isinstance(conteudo, str):
        return True
    return isinstance(conteudo, list) and not any(
        isinstance(b, dict) and b.get("type") == "tool_result" for b in conteudo)


def _resultados_de_ferramenta(d):
    conteudo = (d.get("message") or {}).get("content")
    if d.get("type") != "user" or not isinstance(conteudo, list):
        return []
    return [b for b in conteudo if isinstance(b, dict) and b.get("type") == "tool_result"]


def _negada_por_hook(resultado):
    """'PreToolUse:AskUserQuestion hook error: …' — um PreToolUse que negou a chamada."""
    conteudo = resultado.get("content")
    if isinstance(conteudo, list):
        conteudo = " ".join(b.get("text") or "" for b in conteudo if isinstance(b, dict))
    return bool(resultado.get("is_error")) and bool(NEGADA_POR_HOOK.match(conteudo or ""))


def _stop_bloqueou(d):
    conteudo = (d.get("message") or {}).get("content")
    return d.get("type") == "user" and isinstance(conteudo, str) and conteudo.startswith("Stop hook feedback:")


def ler_ficheiro(caminho, sub=False, agente="principal"):
    """Uma entrada por mensagem do modelo (o mesmo id repete-se por bloco; vale a
    última), com o número do turno — quantas mensagens dele vieram antes — e,
    se a mensagem só existe por causa de um hook, o tipo dessa volta (spec 004)."""
    vistos, usos, com_texto, de_quem = {}, collections.defaultdict(set), set(), {}
    negadas, depois_do_stop = set(), set()
    turno, stop_pendente = 0, False
    try:
        with open(caminho, errors="replace") as f:
            for linha in f:
                try:
                    d = json.loads(linha)
                except ValueError:
                    continue
                if _mensagem_humana(d):
                    turno += 1
                    stop_pendente = False
                    continue
                if _stop_bloqueou(d):
                    stop_pendente = True
                    continue
                for r in _resultados_de_ferramenta(d):
                    if r.get("tool_use_id") in de_quem and _negada_por_hook(r):
                        negadas.add(de_quem[r["tool_use_id"]])
                if d.get("type") != "assistant":
                    continue
                m = d.get("message") or {}
                u = m.get("usage")
                if not u or m.get("model") in (None, "<synthetic>"):
                    continue
                chave = m.get("id") or d.get("uuid")
                if stop_pendente:
                    depois_do_stop.add(chave)
                    stop_pendente = False
                for b in m.get("content") or []:  # só o que a classificação precisa, não os blocos
                    if not isinstance(b, dict):
                        continue
                    if b.get("type") == "tool_use":
                        usos[chave].add(b.get("name"))
                        de_quem[b.get("id")] = chave
                    elif b.get("type") == "text" and (b.get("text") or "").strip():
                        com_texto.add(chave)
                vistos[chave] = (d, m, u, turno)
    except OSError:
        return []
    saida = []
    for chave, (d, m, u, turno) in vistos.items():
        c = custo(m["model"], u)
        saida.append({
            "id": chave, "hook": _volta_de_hook(chave, usos[chave], chave in com_texto, negadas, depois_do_stop),
            "quando": _quando(d.get("timestamp")), "model": m["model"], "sub": sub, "agente": agente,
            "skill": d.get("attributionSkill"), "cwd": d.get("cwd"), "turno": turno,
            "custo": c, "total": sum(c.values()) if c else 0.0,
            "ctx": u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0)
            + u.get("cache_creation_input_tokens", 0),
        })
    return saida


def _volta_de_hook(chave, usos, tem_texto, negadas, depois_do_stop):
    if chave in negadas:
        return "chamada negada"
    if chave in depois_do_stop:
        return "paragem bloqueada"
    if usos and usos <= FERRAMENTAS_TITULO and not tem_texto:
        return "título"
    return None


def ler_sessao(caminho):
    """A sessão principal e os sub-agentes que ela lançou."""
    chamadas = ler_ficheiro(caminho)
    pasta_sub = os.path.join(caminho[: -len(".jsonl")], "subagents")
    for f in glob.glob(os.path.join(pasta_sub, "*.jsonl")):
        try:
            with open(f[: -len(".jsonl")] + ".meta.json") as m:
                agente = json.load(m).get("agentType", "?")
        except (OSError, ValueError):
            agente = "?"
        chamadas += ler_ficheiro(f, sub=True, agente=agente)
    return chamadas


def todas_as_sessoes(base):
    """{session_id: (projeto, caminho)}"""
    return {os.path.basename(f)[: -len(".jsonl")]: (os.path.basename(os.path.dirname(f)), f)
            for f in glob.glob(os.path.join(base, "*", "*.jsonl"))}


def escolher_sessao(base, cwd, env):
    """A sessão onde se está: o id que o Claude Code põe no ambiente; sem ele, a
    mais recente da pasta (pode ser outra sessão viva no mesmo repo)."""
    sess = env.get("CLAUDE_CODE_SESSION_ID")
    if sess and sess in todas_as_sessoes(base):
        return sess
    return sessao_atual(base, cwd)


def sessao_atual(base, cwd):
    """A sessão mais recente da pasta onde se está — a que está a correr agora,
    porque é ela que acabou de escrever no registo."""
    pasta = os.path.join(base, re.sub(r"[^A-Za-z0-9]", "-", cwd.rstrip("/")))
    ficheiros = glob.glob(os.path.join(pasta, "*.jsonl"))
    if not ficheiros:
        return None
    return os.path.basename(max(ficheiros, key=os.path.getmtime))[: -len(".jsonl")]


def _janela(chamadas, ate, dias):
    desde = ate - dt.timedelta(days=dias)
    return [c for c in chamadas if c["quando"] and desde <= c["quando"] <= ate]


def _recente(caminho, ate, dias):
    """Um registo que não mexe desde antes da janela não tem nada dentro dela."""
    try:
        return os.path.getmtime(caminho) >= (ate - dt.timedelta(days=dias)).timestamp()
    except OSError:
        return False


def custos_por_sessao(base, ate, dias=JANELA_DIAS):
    """{session_id: (projeto, custo nos últimos `dias`)} — só sessões com gasto nessa janela."""
    saida = {}
    for sess, (projeto, caminho) in todas_as_sessoes(base).items():
        if not _recente(caminho, ate, dias):
            continue
        total = sum(c["total"] for c in _janela(ler_sessao(caminho), ate, dias))
        if total > 0:
            saida[sess] = (projeto, total)
    return saida


def reservar_refazer(cache, ate):
    """Só um refazer da cache de cada vez: várias sessões e mensagens seguidas
    veriam todas a cache velha e lançariam cada uma o seu."""
    tranca = cache + ".lock"
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    try:
        with open(tranca) as f:
            desde = dt.datetime.fromisoformat(f.read().strip())
        if ate - desde < dt.timedelta(minutes=REFAZER_MINUTOS):
            return False
    except (OSError, ValueError):
        pass
    with open(tranca, "w") as f:
        f.write(ate.isoformat())
    return True


def atualizar_tipicas(base, ate, cache):
    pasta = os.path.dirname(cache)
    os.makedirs(pasta, exist_ok=True)
    try:
        dados = {"data": ate.date().isoformat(),
                 "sessoes": {s: list(v) for s, v in custos_por_sessao(base, ate).items()}}
        tmp = f"{cache}.{os.getpid()}.tmp"
        with open(tmp, "w") as f:
            json.dump(dados, f)
        os.replace(tmp, cache)
        atualizar_calibracao(base, ate, os.path.join(pasta, "calibracao.json"))
        # os avisos já dados de sessões que acabaram há mais de um mês
        for velho in glob.glob(os.path.join(pasta, "avisos-*.json")):
            if not _recente(velho, ate, JANELA_DIAS):
                os.remove(velho)
        return dados
    finally:
        try:
            os.remove(cache + ".lock")
        except OSError:
            pass


def sessoes_da_cache(cache, ate):
    """As sessões da cache, se for de hoje; senão None (calcula-se tudo)."""
    dados = ler_tipicas(cache)
    if dados and dados.get("data") == ate.date().isoformat():
        return dados.get("sessoes")
    return None


def ler_tipicas(cache):
    try:
        with open(cache) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _tipica(sessoes, projeto, excluir):
    do_repo = [v for s, (p, v) in sessoes.items() if p == projeto and s != excluir]
    if len(do_repo) >= MIN_SESSOES_REPO:
        return statistics.median(do_repo), "repo"
    todas = [v for s, (_, v) in sessoes.items() if s != excluir]
    if todas:
        return statistics.median(todas), "todas"
    return None, None


def resumo_sessao(base, sess, ate, sessoes=None):
    """Quanto custou esta sessão e como compara. `sessoes` vem da cache, se houver;
    senão calcula-se agora (lê todos os registos: uns segundos)."""
    todas = todas_as_sessoes(base)
    if sess not in todas:
        return None
    projeto, caminho = todas[sess]
    chamadas = ler_sessao(caminho)
    if sessoes is None:
        sessoes = {s: tuple(v) for s, v in custos_por_sessao(base, ate).items()}
    else:
        sessoes = {s: tuple(v) for s, v in sessoes.items()}
    total = sum(c["total"] for c in chamadas)
    sessoes[sess] = (projeto, sum(c["total"] for c in _janela(chamadas, ate, 30)))
    total_mes = sum(v for _, v in sessoes.values())
    tipica, tipica_de = _tipica(sessoes, projeto, sess)

    por_modelo = collections.Counter()
    por_skill = collections.Counter()
    for c in chamadas:
        por_modelo[c["model"]] += c["total"]
        if c["skill"]:
            por_skill[c["skill"]] += c["total"]
    principais = sorted((c for c in chamadas if not c["sub"] and c["quando"]), key=lambda c: c["quando"])
    turnos = collections.Counter()
    for c in principais:
        turnos[c["turno"]] += c["total"]
    cwd = next((c["cwd"] for c in principais if c["cwd"]), None)
    return {
        "sessao": sess, "projeto": projeto,
        "repo": os.path.basename(cwd.rstrip("/")) if cwd else projeto,
        "custo": total,
        "principal": sum(c["total"] for c in chamadas if not c["sub"]),
        "sub_agentes": sum(c["total"] for c in chamadas if c["sub"]),
        "n_sub": len({c["agente"] for c in chamadas if c["sub"]}),
        "por_modelo": dict(por_modelo),
        "skill_mais_cara": por_skill.most_common(1)[0] if por_skill else None,
        "sem_preco": sorted({c["model"] for c in chamadas if c["custo"] is None}),
        "ctx_max": max((c["ctx"] for c in principais), default=0),
        "ctx_atual": principais[-1]["ctx"] if principais else 0,
        "por_turno": [round(turnos[k], 6) for k in sorted(turnos)],
        "tipica": tipica, "tipica_de": tipica_de,
        "pct_mes": 100 * sessoes[sess][1] / total_mes if total_mes else 0.0,
    }


# --- calibração dos limites do plano (spec 009) ---

def _limites_em(o):
    """Os blocos {resetsAt, rateLimitType, status} de um registo, onde quer que estejam
    (quotaLimits, rate_limit_info…)."""
    if isinstance(o, dict):
        if isinstance(o.get("resetsAt"), (int, float)) and "rateLimitType" in o:
            yield o
        for v in o.values():
            yield from _limites_em(v)
    elif isinstance(o, list):
        for v in o:
            yield from _limites_em(v)


def limites_nos_registos(base, ate, dias=JANELA_DIAS):
    """{(limite, reset): bateu} dos registos recentes; o mesmo reset visto em várias
    sessões é um só."""
    vistos = {}
    for f in glob.glob(os.path.join(base, "*", "*.jsonl")) + glob.glob(os.path.join(base, "*", "*", "subagents", "*.jsonl")):
        if not _recente(f, ate, dias):
            continue
        try:
            with open(f, errors="replace") as fich:
                for linha in fich:
                    if '"resetsAt"' not in linha:
                        continue
                    try:
                        d = json.loads(linha)
                    except ValueError:
                        continue
                    for q in _limites_em(d):
                        lim = LIMITES.get(q.get("rateLimitType"))
                        try:
                            reset = dt.datetime.fromtimestamp(q["resetsAt"], dt.timezone.utc)
                        except (OverflowError, OSError, ValueError):
                            continue
                        if lim:
                            chave = (lim, reset)
                            vistos[chave] = vistos.get(chave, False) or q.get("status") == "rejected"
        except OSError:
            continue
    return vistos


def todas_as_chamadas(base, ate, dias=JANELA_DIAS):
    return [c for _, caminho in todas_as_sessoes(base).values() if _recente(caminho, ate, dias)
            for c in ler_sessao(caminho)]


def _consumo(chamadas, desde, ate):
    return sum(c["total"] for c in chamadas if c["quando"] and desde <= c["quando"] <= ate)


def ler_calibracao(caminho):
    try:
        with open(caminho) as f:
            dados = json.load(f)
        if isinstance(dados, dict):
            return {"auto": dados.get("auto") or [], "manual": dados.get("manual") or [],
                    "reset_semana": dados.get("reset_semana")}
    except (OSError, ValueError):
        pass
    return {"auto": [], "manual": [], "reset_semana": None}


def _guardar_calibracao(caminho, dados):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    tmp = f"{caminho}.{os.getpid()}.tmp"
    with open(tmp, "w") as f:
        json.dump(dados, f)
    os.replace(tmp, caminho)


def _pontos(dados, limite):
    """Os pontos deste limite, do mais recente para o mais antigo."""
    pontos = [p for p in dados.get("auto", []) + dados.get("manual", [])
              if isinstance(p, dict) and p.get("limite") == limite and p.get("pct") and p.get("consumo")]
    return sorted(pontos, key=lambda p: p.get("quando") or "", reverse=True)


def capacidades(dados):
    """{limite: o que cabe nele, no peso do custo à API} — mediana dos pontos mais recentes."""
    saida = {}
    for limite in DURACAO:
        pontos = _pontos(dados, limite)[:PONTOS_MEDIANA]
        saida[limite] = statistics.median(p["consumo"] * 100 / p["pct"] for p in pontos) if pontos else None
    return saida


def atualizar_calibracao(base, ate, caminho, chamadas=None, limites=None):
    """Refaz os pontos automáticos (cada limite batido = 100%) e mantém os manuais."""
    if chamadas is None:
        chamadas = todas_as_chamadas(base, ate)
    if limites is None:
        limites = limites_nos_registos(base, ate)
    dados = ler_calibracao(caminho)
    auto = []
    for (limite, reset), bateu in sorted(limites.items()):
        consumo = _consumo(chamadas, reset - DURACAO[limite], reset)
        if bateu and consumo > 0:
            auto.append({"limite": limite, "quando": reset.isoformat(), "consumo": round(consumo, 6), "pct": 100})
    dados["auto"] = auto
    _guardar_calibracao(caminho, dados)
    return dados


def _ultimo_reset_semanal(reset, ate):
    dia, hora, minuto = reset
    local = ate.astimezone(FUSO)
    r = local.replace(hour=hora, minute=minuto, second=0, microsecond=0) - dt.timedelta(
        days=(local.weekday() - dia) % 7)
    if r > local:
        r -= dt.timedelta(days=7)
    return r.astimezone(dt.timezone.utc)


def janela_atual(limite, ate, limites=None, reset_semana=None):
    """(início, fim) da janela deste limite que está a correr agora."""
    if limite == "semana" and reset_semana:
        return _ultimo_reset_semanal(reset_semana, ate), ate
    a_correr = [r for (l, r) in (limites or {}) if l == limite and r > ate]
    if a_correr:
        return min(a_correr) - DURACAO[limite], ate
    return ate - DURACAO[limite], ate


def _ler_pedido(args):
    """['5h', '40%', 'semana', '22%', 'reset', 'ter', '9h'] → ({'5h': 40.0, …}, (1, 9, 0) ou None)."""
    pcts, reset, i = {}, None, 0
    while i < len(args):
        a = args[i].lower()
        if a in DURACAO and i + 1 < len(args):
            m = re.fullmatch(r"(\d+(?:[.,]\d+)?)%?", args[i + 1])
            if not m or not 0 < float(m.group(1).replace(",", ".")) <= 100:
                raise ValueError(f"percentagem inválida: {args[i + 1]}")
            pcts[a] = float(m.group(1).replace(",", "."))
            i += 2
        elif a == "reset" and i + 2 < len(args):
            dia = args[i + 1].lower()[:3].replace("á", "a")
            m = re.fullmatch(r"(\d{1,2})h(\d{2})?", args[i + 2].lower())
            if dia not in DIAS_SEMANA or not m or int(m.group(1)) > 23 or int(m.group(2) or 0) > 59:
                raise ValueError(f"reset inválido: {' '.join(args[i + 1:i + 3])}")
            reset = (DIAS_SEMANA.index(dia), int(m.group(1)), int(m.group(2) or 0))
            i += 3
        else:
            raise ValueError(f"não percebi: {args[i]}")
    if not pcts:
        raise ValueError("falta a percentagem (ex.: 5h 40% semana 22%)")
    return pcts, reset


def calibrar(base, ate, caminho, args):
    """Um ponto manual por limite: o consumo da janela atual é a % dada."""
    pcts, reset = _ler_pedido(args)
    dados = ler_calibracao(caminho)
    if reset:
        dados["reset_semana"] = list(reset)
    chamadas = todas_as_chamadas(base, ate, dias=8)
    limites = limites_nos_registos(base, ate, dias=8)
    for limite, pct in pcts.items():
        desde, fim = janela_atual(limite, ate, limites, dados.get("reset_semana"))
        dados["manual"].append({"limite": limite, "quando": ate.isoformat(),
                                "consumo": round(_consumo(chamadas, desde, fim), 6), "pct": pct})
    _guardar_calibracao(caminho, dados)
    return dados


def _pct(valor, cap):
    """'40%' de um limite, ou '—' se ainda não se sabe quanto cabe nele."""
    if not cap:
        return "—"
    p = 100 * valor / cap
    return f"{p:.1f}%" if p < 1 else f"{p:.0f}%"


def linha_calibracao(dados):
    partes = []
    for limite in DURACAO:
        pontos = _pontos(dados, limite)
        if pontos:
            quando = _quando(pontos[0]["quando"])
            n = len(pontos)
            partes.append(f"{limite} com {n} {'ponto' if n == 1 else 'pontos'}"
                          + (f" ({quando.astimezone(FUSO):%d/%m})" if quando else ""))
        else:
            partes.append(f"{limite} sem pontos")
    linha = "Calibrado: " + ", ".join(partes) + "."
    if any(not _pontos(dados, l) for l in DURACAO):
        linha += (" A % de um limite sem pontos fica —; para a ter já, `/metodo:gastos calibrar` "
                  "com os valores do /usage.")
    return linha


def _vezes(a, b):
    return f"{a / b:.1f}".rstrip("0").rstrip(".") + "×"


def _mil(n):
    return f"{round(n / 1000)} mil"


def _comparacao(r):
    if not r["tipica"]:
        return "ainda sem sessões para comparar"
    de = f"do {r['repo']}" if r["tipica_de"] == "repo" else "de todos os repos"
    return f"{_vezes(r['custo'], r['tipica'])} a sessão típica {de}"


def texto_fecho(r, calibracao=None):
    dados = calibracao or {"auto": [], "manual": []}
    cap = capacidades(dados)
    plano = []
    if cap["semana"]:
        plano.append(f"{_pct(r['custo'], cap['semana'])} do limite semanal")
    if cap["5h"]:
        plano.append(f"≈ {_pct(r['custo'], cap['5h'])} de uma janela de 5h")
    cabeca = f"{plano[0]} ({plano[1]})" if len(plano) == 2 else "".join(plano)
    if r["tipica"]:
        linha = f"- **Esta sessão{': ' + cabeca if cabeca else ''}** — {_comparacao(r)} ({r['custo']:.2f} $)"
    else:  # sem com que comparar, o $ fica com a sessão
        cabeca = f"{cabeca} ({r['custo']:.2f} $)" if cabeca else f"{r['custo']:.2f} $"
        linha = f"- **Esta sessão: {cabeca}** — {_comparacao(r)}"
    linhas = [f"{linha}; {r['pct_mes']:.1f}% dos últimos 30 dias."]
    total = r["custo"] or 1

    def peso(v):
        return f"{100 * v / total:.0f}% ({v:.2f} $)"

    onde = []
    if r["sub_agentes"] > 0:
        onde.append(f"principal {peso(r['principal'])}, sub-agentes {peso(r['sub_agentes'])}")
    if len(r["por_modelo"]) > 1:
        onde.append(", ".join(f"{m.removeprefix('claude-')} {peso(v)}"
                              for m, v in sorted(r["por_modelo"].items(), key=lambda kv: -kv[1])))
    if r["skill_mais_cara"]:
        s, v = r["skill_mais_cara"]
        onde.append(f"a skill mais cara foi {s}, {peso(v)}")
    if onde:
        linhas.append("- **Onde pesou:** " + "; ".join(onde) + ".")
    conselho = ""
    if r["ctx_max"] >= AVISO_CONTEXTO[0]:
        conselho = (f" Cada mensagem relê a conversa toda: devia ter havido passagem para "
                    f"sessão nova (ou `/compact`) aos {_mil(AVISO_CONTEXTO[0])}.")
    linhas.append(f"- **Contexto:** chegou a {_mil(r['ctx_max'])} tokens.{conselho}")
    if r["sem_preco"]:
        linhas.append(f"- Sem preço na tabela (ficaram de fora): {', '.join(r['sem_preco'])}.")
    if not all(cap.values()):
        linhas.append(f"- {linha_calibracao(dados)}")
    return "\n".join(linhas)


def limites_passados(r):
    passados = {f"ctx{n // 1000}" for n in AVISO_CONTEXTO if r["ctx_atual"] >= n}
    if r.get("tipica"):
        passados |= {f"custo{k}x" for k in AVISO_CUSTO if r["custo"] >= k * r["tipica"]}
    if r.get("cap5h"):
        passados |= {f"pct5h{p}" for p in AVISO_PCT_5H if r["custo"] >= p / 100 * r["cap5h"]}
    return passados


def texto_aviso(r):
    # o que custou cada mensagem dele, com todas as chamadas que ela desencadeou
    por_msg = statistics.mean(r["por_turno"][-3:]) if r["por_turno"] else 0
    limpa = 40_000
    cap = r.get("cap5h")
    partes = []
    if r["ctx_atual"] >= AVISO_CONTEXTO[0]:
        partes.append(f"{_mil(r['ctx_atual'])} tokens de contexto")
    if cap:
        tipica = f", {_vezes(r['custo'], r['tipica'])} a sessão típica" if r.get("tipica") else ""
        partes.append(f"≈ {_pct(r['custo'], cap)} de uma janela de 5h{tipica} ({r['custo']:.2f} $)")
        msg = f"≈ {_pct(por_msg, cap)} da janela de 5h ({por_msg:.2f} $)"
    else:
        if r.get("tipica") and r["custo"] >= AVISO_CUSTO[0] * r["tipica"]:
            partes.append(f"{r['custo']:.2f} $ ({_vezes(r['custo'], r['tipica'])} a sessão típica)")
        msg = f"~{por_msg:.2f} $"
    cabeca = " e ".join(partes) or f"{r['custo']:.2f} $"
    ganho = ""
    if r["ctx_atual"] >= 2 * limpa:
        ganho = f", cada mensagem umas {round(r['ctx_atual'] / limpa)}× mais barata"
    return f"""Aviso de gastos (hook do plugin metodo): esta sessão vai em {cabeca}; cada mensagem dele custa agora {msg} (média das últimas 3, com todas as chamadas que cada uma desencadeou).

Começa a tua resposta com este aviso numa linha (⚠ …) e as três opções com as consequências de cada uma, curtas, adaptadas ao que está a meio nesta sessão — depois responde ao que ele pediu:
- Sessão nova com passagem: escreves o que falta, com detalhe para retomar sem esta conversa, numa issue com a label `vez:minha` (repo sem docs/EM-CURSO.md) ou no docs/EM-CURSO.md (repo que ainda o tem) — /metodo:em-curso. Perde-se: o raciocínio desta conversa e tudo o que não ficar escrito. Ganha-se: contexto limpo (~{_mil(limpa)}){ganho}.
- /compact (é ele que o corre): continua aqui. Perde-se: o detalhe das mensagens antigas — outputs de comandos, ficheiros já lidos, nuances de decisões que não ficaram escritas; o resumo guarda o essencial e pode ser preciso reler ficheiros (o que também custa). Ganha-se: a conversa encolhe sem mudar de sessão.
- Continuar como está: nada se perde; cada mensagem custa {msg} e sobe à medida que a conversa cresce.""" + (
        "" if cap else f"\n{NOTA}")


def _tabela(titulo, chamadas, chave, n=8):
    total = sum(c["total"] for c in chamadas) or 1
    acc = collections.Counter()
    for c in chamadas:
        acc[chave(c)] += c["total"]
    linhas = [f"\n**{titulo}**"]
    for k, v in acc.most_common(n):
        linhas.append(f"- {k}: {100 * v / total:.0f}% ({v:.2f} $)")
    return linhas


def _seccao_hooks(cs, sessoes, total):
    voltas = [c for c in cs if c["hook"]]
    if not voltas:
        return ["\n**Hooks:** sem voltas extra."]
    custo_hooks = sum(c["total"] for c in voltas)
    afetadas = {(c["sessao"], c["repo"]) for c in voltas}
    custo_afetadas = sum(sessoes[s] for s in afetadas)
    linhas = [f"\n**Hooks:** {100 * custo_hooks / total:.0f}% do total ({custo_hooks:.2f} $) em "
              f"{len(voltas)} voltas, {len(afetadas)} sessões; "
              f"{100 * custo_hooks / custo_afetadas if custo_afetadas else 0:.0f}% do custo dessas sessões."]
    for tipo in TIPOS_HOOK:
        deste = [c for c in voltas if c["hook"] == tipo]
        if deste:
            v = sum(c['total'] for c in deste)
            linhas.append(f"- {tipo}: {100 * v / total:.0f}% ({v:.2f} $, {len(deste)} voltas)")
    return linhas


def _faixa(ctx):
    limites = (0, 50_000, 100_000, 200_000, 400_000)
    for baixo, cima in zip(limites, limites[1:]):
        if ctx < cima:
            return f"{baixo // 1000}–{_mil(cima)}"
    return f"mais de {_mil(limites[-1])}"


def titulo(caminho):
    """O nome que ele vê na sessão (MONEY, ÁS 2…), o último que lhe foi dado."""
    nome = None
    try:
        with open(caminho, errors="replace") as f:
            for linha in f:
                if '"custom-title"' in linha:
                    try:
                        nome = json.loads(linha).get("customTitle") or nome
                    except ValueError:
                        pass
    except OSError:
        pass
    return nome


def _repo(c, projeto):
    return os.path.basename(c["cwd"].rstrip("/")) if c.get("cwd") else projeto


def relatorio(base, ate, calibracao=None):
    por_sessao, nomes = {}, {}
    for sess, (projeto, caminho) in todas_as_sessoes(base).items():
        if not _recente(caminho, ate, JANELA_DIAS):
            continue
        nomes[sess] = titulo(caminho)
        cs = ler_sessao(caminho)
        principal_cwd = next((c["cwd"] for c in cs if not c["sub"] and c["cwd"]), None)
        for c in cs:
            c["repo"] = os.path.basename(principal_cwd.rstrip("/")) if principal_cwd else projeto
            c["sessao"] = sess
        por_sessao[sess] = cs
    todas = [c for cs in por_sessao.values() for c in cs]
    limites = limites_nos_registos(base, ate)
    dados = atualizar_calibracao(base, ate, calibracao or caminho_calibracao(os.path.dirname(base)),
                                 chamadas=todas, limites=limites)
    cap = capacidades(dados)
    desde, fim = janela_atual("5h", ate, limites)
    em_5h = _consumo(todas, desde, fim)
    saida = [f"## Janela de 5h atual: {_pct(em_5h, cap['5h'])} do limite de 5h ({em_5h:.2f} $)"]
    for dias in (7, JANELA_DIAS):
        cs = _janela(todas, ate, dias)
        total = sum(c["total"] for c in cs)
        sessoes = collections.Counter()
        for c in cs:
            sessoes[(c["sessao"], c["repo"])] += c["total"]
        valores = sorted(sessoes.values(), reverse=True)
        if dias == 7:
            plano = f"{_pct(total, cap['semana'])} do limite semanal"
        else:
            plano = f"média de {_pct(total * 7 / dias, cap['semana'])} por semana"
        saida.append(f"\n## Últimos {dias} dias: {plano} ({total:.2f} $) em {len(sessoes)} sessões")
        if not cs:
            continue
        if total == 0:  # só modelos sem preço nesta janela
            sem = sorted({c["model"] for c in cs})
            saida.append(f"Sem preço na tabela (ficaram de fora): {', '.join(sem)}.")
            continue
        top = sum(valores[:5])
        tipica = statistics.median(valores)
        saida.append(f"Sessão típica: {_pct(tipica, cap['semana'])} do limite semanal ({tipica:.2f} $); "
                     f"as 5 mais caras = "
                     f"{100 * top / total:.0f}% do total.")
        saida += _tabela("Repo", cs, lambda c: c["repo"])
        saida += _tabela("Modelo", cs, lambda c: c["model"].removeprefix("claude-"))
        saida += _tabela("Principal / sub-agentes", cs,
                         lambda c: f"sub-agente {c['agente']}" if c["sub"] else "principal")
        saida += _tabela("Skill ativa", cs, lambda c: c["skill"] or "(nenhuma)")
        saida += _tabela("Contexto de cada chamada", cs, lambda c: _faixa(c["ctx"]))
        comp = collections.Counter()
        for c in cs:
            if c["custo"]:
                comp.update(c["custo"])
        saida.append("\n**Componentes:** " + ", ".join(
            f"{k} {100 * v / total:.0f}%" for k, v in comp.most_common()))
        saida += _seccao_hooks(cs, sessoes, total)
        saida.append("\n**Sessões mais caras**")
        for (s, repo), v in sessoes.most_common(5):
            nome = f"{nomes[s]} ({repo})" if nomes.get(s) else f"{repo} `{s[:8]}`"
            vezes = f", {_vezes(v, tipica)} a típica" if tipica else ""
            saida.append(f"- {nome}: {_pct(v, cap['semana'])} do limite semanal{vezes} ({v:.2f} $)")
        sem = sorted({c["model"] for c in cs if c["custo"] is None})
        if sem:
            saida.append(f"\nSem preço na tabela (ficaram de fora): {', '.join(sem)}.")
    saida.append(f"\n{linha_calibracao(dados)}")
    return "\n".join(saida).lstrip()


def main(argv):
    base = os.path.join(config_dir(), "projects")
    ate = agora()
    if argv[:1] == ["sessao"]:
        sess = argv[1] if len(argv) >= 2 else escolher_sessao(base, os.getcwd(), os.environ)
        sessoes = sessoes_da_cache(caminho_cache(config_dir()), ate)
        r = resumo_sessao(base, sess, ate, sessoes=sessoes) if sess else None
        cal = ler_calibracao(caminho_calibracao(config_dir()))
        print(texto_fecho(r, cal) if r else f"Sessão {sess or 'atual'} não encontrada em {base}.")
    elif argv[:1] == ["relatorio"]:
        print(relatorio(base, ate, caminho_calibracao(config_dir())))
    elif argv[:1] == ["calibrar"]:
        try:
            dados = calibrar(base, ate, caminho_calibracao(config_dir()), argv[1:])
        except ValueError as erro:
            print(f"calibrar: {erro}. Ex.: gastos.py calibrar 5h 40% semana 22% reset ter 9h")
            return 1
        for limite, cap in capacidades(dados).items():
            n = len(_pontos(dados, limite))
            pontos = f"{n} {'ponto' if n == 1 else 'pontos'}"
            print(f"- {limite}: " + (f"cabem ~{cap:.2f} $ (custo à API), com {pontos}" if cap else "sem pontos"))
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
