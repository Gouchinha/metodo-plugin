#!/usr/bin/env bash
# Hook `Stop` do Claude Code (ligado no `hooks/hooks.json` do plugin): antes de o Claude
# dar uma resposta por acabada, se houver código alterado por commitar, corre a
# verificação — lint, tipos e testes. Se falhar, sai com código 2 e o erro volta
# ao Claude, que é obrigado a continuar em vez de parar com a verificação
# vermelha.
#
# Decisão do utilizador, 2026-09-18. O `npm run ci` já era regra no CLAUDE.md,
# mas uma regra em prosa depende de alguém se lembrar; isto não.
#
# - Só docs (`docs/`, `*.md`) alterados → não corre nada.
# - O comando é o primeiro que existir (spec 029, US3): a linha
#   `Verificar: <comando>` do `AGENTS.md`; o script `verificar:local` do
#   `package.json` (spec 033, US2: lint, tipos e os testes do que mudou);
#   com `package.json`, lint, tipos e testes; o `scripts/verificar.sh`.
# - Não corre o `build` (é o que mais demora); o CI e o `npm run ci` apanham-no.
# - Com `package.json` e sem `node_modules` (um worktree acabado de criar),
#   bloqueia a pedir o `npm ci`, e conta para os 3 (spec 011).
# - Um `git mv` de `docs/` para código conta como código (`--no-renames`: o
#   destino aparece na sua própria linha).
# - No máximo 3 bloqueios seguidos. Ao 4.º deixa parar e avisa, para um
#   problema que o Claude não consegue resolver sozinho não virar um ciclo
#   infinito — nesse caso tem de o dizer ao utilizador. A paragem seguinte
#   volta a ter 3: é uma volta nova, depois de o Claude ter dito o problema ao
#   utilizador (decisão dele, 2026-10-15).
# - O contador é da sessão (o `session_id` do JSON do hook), para a sobra de
#   uma sessão antiga não encurtar os 3 de uma nova. Sem `session_id`, é um
#   contador só por repo.
# - Verifica a pasta da sessão, não a principal (spec 011): o worktree em que
#   está o `cwd` do JSON do hook, se for deste repo (em `.claude/worktrees/`,
#   noutro sítio, ou uma subpasta de um deles). Assim o trabalho a meio de uma
#   sessão não bloqueia o fim de outra no mesmo repo. Sem `cwd`, ou com ele
#   fora do git ou noutro repo, é o $CLAUDE_PROJECT_DIR.
#
# - A verificação corre dentro da fila da máquina (spec 033, US1): o CPU só
#   aguenta algumas ao mesmo tempo, e muitas sessões acabam turnos juntas.
#   Com a `fila.sh` do plugin (ou a ao lado deste script) à mão usa-a; uma cópia deste script num repo que
#   não sabe onde está o plugin usa a mesma convenção de locks diretamente
#   (`/tmp/metodo-verificar-<n>.lock`, metade dos núcleos, 15 min no máximo).
#   O `timeout` do hook tem de cobrir a espera máxima mais a verificação.
#
# Vive no plugin `metodo` (`hooks/hooks.json` liga-o no `Stop`, spec 036) e
# serve todos os repos. Enquanto o `.claude/settings.json` de um repo ainda
# ligar a cópia dele (`scripts/verificar-fim.sh`), cede-lhe a vez, para a
# verificação não correr duas vezes. Recebe o repo como 1.º argumento (a raiz
# `~/repos` chama-o em cada repo alterado); por omissão, $CLAUDE_PROJECT_DIR; o
# argumento ganha ao `cwd`. Com argumento nunca cede.
set -uo pipefail

# Corre "$@" dentro da fila da máquina (spec 033, US1).
na_fila() {
	local fila dir vagas maximo n inicio
	for fila in "${CLAUDE_PLUGIN_ROOT:-/nao-existe}/hooks/fila.sh" \
		"$(dirname "$0")/fila.sh"; do
		[ -f "$fila" ] && { bash "$fila" "$@"; return; }
	done
	# Sem a fila.sh: a mesma convenção de locks, direta.
	# Já dentro de uma vaga de um antepassado (#245): não pede outra.
	[ -n "${METODO_NA_FILA:-}" ] && { "$@"; return; }
	dir="${METODO_FILA_DIR:-/tmp}"
	vagas="${METODO_VAGAS:-$(($(nproc 2>/dev/null || echo 2) / 2))}"
	[ "$vagas" -ge 1 ] 2>/dev/null || vagas=1
	maximo="${METODO_FILA_MAX:-900}"
	inicio=$SECONDS
	while [ $((SECONDS - inicio)) -lt "$maximo" ]; do
		for ((n = 1; n <= vagas; n++)); do
			exec 9>"$dir/metodo-verificar-$n.lock"
			flock -n 9 && { METODO_NA_FILA=1 "$@"; return; }
			exec 9>&-
		done
		sleep "${METODO_FILA_PASSO:-1}"
	done
	echo "fila: $((maximo / 60)) min à espera, corre fora da fila" >&2
	"$@"
}

# O árbitro do repo (spec 029, US3): o comando da linha `Verificar: <comando>`
# do AGENTS.md (com ou sem lista, negrito e backticks). `Verificar só o que
# mudou:` (spec 037) é outra linha e não conta. Sai ≠0 sem linha ou sem comando.
comando_do_agents_md() {
	local linha comando
	[ -f AGENTS.md ] || return 1
	linha=$(grep -m 1 -E '^[[:space:]]*([-*][[:space:]]+)?(\*\*)?Verificar:(\*\*)?[[:space:]]' AGENTS.md) || return 1
	if [[ $linha == *\`*\`* ]]; then
		comando=$(printf '%s' "$linha" | sed -n 's/^[^`]*`\([^`]*\)`.*/\1/p')
	else
		comando=$(printf '%s' "$linha" | sed -E 's/^[[:space:]]*([-*][[:space:]]+)?(\*\*)?Verificar:(\*\*)?[[:space:]]*//; s/[[:space:]]+$//')
	fi
	[ -n "$comando" ] || return 1
	printf '%s' "$comando"
}

entrada=$(cat 2>/dev/null || true)
sessao=$(printf '%s' "$entrada" |
	grep -o '"session_id"[[:space:]]*:[[:space:]]*"[^"]*"' | head -n 1 |
	sed 's/.*"\([^"]*\)"$/\1/' | tr -cd 'A-Za-z0-9_-')

cwd=$(printf '%s' "$entrada" |
	grep -o '"cwd"[[:space:]]*:[[:space:]]*"[^"]*"' | head -n 1 |
	sed 's/.*"\([^"]*\)"$/\1/')

raiz="${1:-${CLAUDE_PROJECT_DIR:-$(pwd)}}"
cd "$raiz" 2>/dev/null || exit 0
git rev-parse --is-inside-work-tree >/dev/null 2>&1 || exit 0

# A pasta da sessão (spec 011): com o repo vindo do argumento, é esse; senão,
# o worktree do `cwd`, se for deste repo.
if [ -z "${1:-}" ] && [ -n "$cwd" ]; then
	comum=$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null)
	topo=$(cd "$cwd" 2>/dev/null && git rev-parse --show-toplevel 2>/dev/null)
	if [ -n "$topo" ] && [ "$(cd "$topo" && git rev-parse --path-format=absolute --git-common-dir)" = "$comum" ]; then
		raiz=$topo
	fi
fi
cd "$(git -C "$raiz" rev-parse --show-toplevel)" || exit 0

# Cede à cópia do repo enquanto o settings dele a ligar no Stop (spec 036) — e
# só se a cópia existir e não for este mesmo script (senão uma cópia desta
# versão em scripts/ cedia a si própria e saía sempre 0 sem verificar).
if [ -z "${1:-}" ] && [ -f .claude/settings.json ] && [ -f scripts/verificar-fim.sh ] &&
	[ "$(realpath "$0")" != "$(realpath scripts/verificar-fim.sh)" ] &&
	python3 - <<'PY' 2>/dev/null
import json, sys
try:
    stop = json.load(open(".claude/settings.json"))["hooks"]["Stop"]
    sys.exit(0 if any("scripts/verificar-fim.sh" in h.get("command", "")
                      for g in stop for h in g["hooks"]) else 1)
except Exception:
    sys.exit(1)
PY
then
	exit 0
fi

git_dir=$(git rev-parse --git-dir)
contador="$git_dir/claude-verificacao-falhas${sessao:+-$sessao}"
# Os contadores parados há mais de um dia não servem a ninguém (sessões que
# acabaram, ou a sobra da versão sem `session_id`); uma sessão que volte ao
# fim de um dia recomeça com 3.
find "$git_dir" -maxdepth 1 -name 'claude-verificacao-falhas*' -mmin +1440 -delete 2>/dev/null

alterados=$(git -c core.quotePath=false status --porcelain --no-renames --untracked-files=all |
	grep -vE '^.. "?(docs/|\.capturas/|.*\.md"?$)' || true)
if [ -z "$alterados" ]; then
	rm -f "$contador"
	exit 0
fi

# Node 22 do nvm: o do PATH é o 18, e nele o vitest nem arranca.
if [ -s "$HOME/.nvm/nvm.sh" ]; then
	# shellcheck disable=SC1091
	. "$HOME/.nvm/nvm.sh" >/dev/null 2>&1
	nvm use 22 >/dev/null 2>&1 || true
fi

if comando_do_agents=$(comando_do_agents_md) && [ -n "$comando_do_agents" ]; then
	# Spec 029, US3: a linha `Verificar: <comando>` do AGENTS.md é o árbitro
	# de qualquer agente, e ganha a tudo o que está abaixo.
	comando=$comando_do_agents
elif [ -f package.json ] && grep -q '"verificar:local"' package.json; then
	# Spec 033, US2: o repo declara o que verificar só do que mudou; a suite
	# inteira e o build ficam para a CI.
	comando='npm run --silent verificar:local'
elif [ -f package.json ]; then
	# Só os scripts que o package.json tem: o plugin corre em qualquer repo, e
	# o `npm run` de um script em falta falha com "Missing script".
	comando=$(python3 - <<'PY' 2>/dev/null
import json
try:
    scripts = json.load(open("package.json")).get("scripts", {})
except Exception:
    scripts = {}
print(" && ".join(f"npm run --silent {n}" for n in ("lint", "check", "test") if n in scripts))
PY
	)
	[ -n "$comando" ] || exit 0
elif [ -f .claude-plugin/marketplace.json ]; then
	# claude-kit: o mesmo que o CI dele corre (testes dos hooks e do plugin).
	[ -x scripts/verificar.sh ] || exit 0
	comando='scripts/verificar.sh'
elif [ -f gradlew ]; then
	# voiceinput: app Android. O scripts/verificar.sh dela corre o Gradle
	# (testes e lint) com o JDK 17 e o SDK; sem ele não há o que correr.
	[ -x scripts/verificar.sh ] || exit 0
	comando='scripts/verificar.sh'
elif [ -x scripts/verificar.sh ]; then
	# playlistextension: sem package.json, o mesmo que o CI dela corre.
	comando='scripts/verificar.sh && node --experimental-default-type=module --test tests/*.test.js'
else
	exit 0
fi

# Um worktree acabado de criar não tem `node_modules`: o lint nem arranca, e o
# erro parecia um teste vermelho. Bloqueia com o motivo, sem correr o `npm ci`
# (seria lento e escondido dentro do hook).
sem_dependencias=
if [ -f package.json ] && [ ! -d node_modules ]; then
	sem_dependencias=1
elif saida=$(na_fila bash -c "$comando" 2>&1); then
	rm -f "$contador"
	exit 0
fi

falhas=$(($(cat "$contador" 2>/dev/null || echo 0) + 1))
echo "$falhas" >"$contador"

nome=$(basename "$(pwd)")
if [ "$falhas" -gt 3 ]; then
	rm -f "$contador"
	echo "[$nome] verificação vermelha há 4 tentativas seguidas — deixo parar, mas diz ao utilizador o que está a falhar e porquê." >&2
	exit 0
fi

if [ -n "$sem_dependencias" ]; then
	echo "[$nome] falta o \`npm ci\` neste worktree (tentativa $falhas de 3) — sem dependências, o lint e os testes nem arrancam. Corre \`npm ci\` aqui e volta a parar." >&2
	exit 2
fi

{
	echo "[$nome] verificação vermelha (tentativa $falhas de 3) — não dês a tarefa por terminada."
	echo "Corrige e volta a parar. Se for um teste escrito antes da implementação, de propósito, acaba a implementação."
	echo "--- últimas linhas ---"
	echo "$saida" | tail -n 60
} >&2
exit 2
