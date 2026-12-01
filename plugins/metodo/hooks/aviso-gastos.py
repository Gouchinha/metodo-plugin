#!/usr/bin/env python3
"""Hook UserPromptSubmit do plugin metodo: avisa quando a sessão fica cara.
Pedido dele, 2026-10-08.

A cada mensagem dele, vê a sessão atual (e os sub-agentes dela). Quando passa
um limite ainda não avisado — contexto de 500 mil ou 800 mil tokens, ou o
dobro ou o quádruplo da sessão típica do repo, ou 25% e 50% do limite de 5h
do plano (spec 009, com a calibração de gastos.py) — passa ao Claude, em
additionalContext, o aviso e as opções (passagem para sessão nova, /compact,
continuar) com as consequências de cada uma; o Claude começa a resposta com
isso. Cada limite avisa uma vez por sessão.

A sessão típica vem de uma cache diária (calculá-la lê todos os registos);
se a cache é de outro dia, refaz-se em segundo plano e usa-se a que há. Sem
cache, só os limites de contexto avisam. Falhar nunca trava a mensagem.

Testes: testar_gastos.py, ao lado deste ficheiro.
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gastos  # noqa: E402


def refazer_cache_em_fundo(cache):
    codigo = ("import sys, gastos, os; "
              "gastos.atualizar_tipicas(os.path.join(gastos.config_dir(), 'projects'), "
              "gastos.agora(), sys.argv[1])")
    subprocess.Popen([sys.executable, "-c", codigo, cache], cwd=os.path.dirname(os.path.abspath(__file__)),
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


def main():
    try:
        entrada = json.load(sys.stdin)
    except ValueError:
        return
    transcript = entrada.get("transcript_path") or ""
    if not transcript.endswith(".jsonl") or not os.path.exists(transcript):
        return
    sess = entrada.get("session_id") or os.path.basename(transcript)[: -len(".jsonl")]
    base = os.path.dirname(os.path.dirname(transcript))
    config = gastos.config_dir()
    cache = gastos.caminho_cache(config)
    ate = gastos.agora()

    tipicas = gastos.ler_tipicas(cache)
    velha = not tipicas or tipicas.get("data") != ate.date().isoformat()
    if velha and not os.environ.get("METODO_GASTOS_SEM_REFAZER") and gastos.reservar_refazer(cache, ate):
        refazer_cache_em_fundo(cache)
    r = gastos.resumo_sessao(base, os.path.basename(transcript)[: -len(".jsonl")], ate,
                             sessoes=(tipicas or {}).get("sessoes", {}))
    if not r:
        return
    if not tipicas:
        r["tipica"] = None  # sem cache não há com que comparar o custo
    r["cap5h"] = gastos.capacidades(gastos.ler_calibracao(gastos.caminho_calibracao(config)))["5h"]

    estado = os.path.join(config, "metodo-gastos", f"avisos-{sess}.json")
    try:
        with open(estado) as f:
            avisados = set(json.load(f))
    except (OSError, ValueError):
        avisados = set()
    novos = gastos.limites_passados(r) - avisados
    if not novos:
        return
    os.makedirs(os.path.dirname(estado), exist_ok=True)
    with open(estado, "w") as f:
        json.dump(sorted(avisados | novos), f)

    print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                             "additionalContext": gastos.texto_aviso(r)}},
                     ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as erro:  # um aviso que falha nunca pode travar a mensagem
        print(f"aviso-gastos: {erro}", file=sys.stderr)
