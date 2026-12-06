#!/usr/bin/env bash
# Fila de verificação da máquina (spec 033, US1): `fila.sh <comando…>` só
# corre o comando quando apanha uma das vagas da máquina, para o CPU nunca ter
# mais verificações do que aguenta, por muitas sessões e repos que haja.
#
# - As vagas são ficheiros `/tmp/metodo-verificar-<n>.lock` (n = 1…vagas),
#   tomados com `flock -n`, um de cada vez. A fila é da máquina, não do repo.
# - Vagas por omissão: metade dos núcleos, no mínimo 1 (`METODO_VAGAS`).
# - Enquanto espera, escreve uma linha (no máximo uma por 30 s).
# - Nunca fica presa: ao fim de 15 min (`METODO_FILA_MAX`, em segundos) corre
#   na mesma, fora da fila. O lock é do descritor: um processo morto solta-o.
# - Sai com o código de saída do comando.
# - Spec 033, US3: se o comando passa e a árvore estava limpa antes, deixa em
#   `$(git rev-parse --git-dir)/metodo-verificado` o hash da árvore verificada
#   (`HEAD^{tree}`), que o hook do `git push` confere (marcador da spec 039).
# - Issue #245: ao apanhar uma vaga exporta `METODO_NA_FILA=1`; quem a encontra
#   já definida corre dentro da vaga de um antepassado e não pede outra (senão
#   uma fila dentro da fila esperava por si própria até ao tempo limite).
#
# Variáveis, para os testes: METODO_FILA_DIR (onde ficam os locks, por omissão
# /tmp), METODO_FILA_AVISO (segundos entre avisos, 30), METODO_FILA_PASSO
# (segundos entre tentativas, 1).
set -u

[ "$#" -gt 0 ] || { echo "uso: fila.sh <comando…>" >&2; exit 2; }

dir="${METODO_FILA_DIR:-/tmp}"
nucleos=$(nproc 2>/dev/null || echo 2)
vagas="${METODO_VAGAS:-$((nucleos / 2))}"
case "$vagas" in '' | *[!0-9]*) vagas=$((nucleos / 2)) ;; esac
[ "$vagas" -ge 1 ] || vagas=1
maximo="${METODO_FILA_MAX:-900}"
aviso="${METODO_FILA_AVISO:-30}"
passo="${METODO_FILA_PASSO:-1}"

# Quantas vagas estão tomadas neste momento.
a_correr() {
	local n=1 c=0
	while [ "$n" -le "$vagas" ]; do
		[ -e "$dir/metodo-verificar-$n.lock" ] &&
			! (flock -n 8) 8>"$dir/metodo-verificar-$n.lock" 2>/dev/null && c=$((c + 1))
		n=$((n + 1))
	done
	echo "$c"
}

# Tenta apanhar uma vaga; com sucesso deixa-a no descritor 9.
apanhar() {
	local n=1
	while [ "$n" -le "$vagas" ]; do
		exec 9>"$dir/metodo-verificar-$n.lock" || return 1
		flock -n 9 && return 0
		exec 9>&-
		n=$((n + 1))
	done
	return 1
}

inicio=$SECONDS
ultimo_aviso=-999999
fora_da_fila=
# Já dentro de uma vaga (de um antepassado): não pede outra nem espera (#245).
while [ -z "${METODO_NA_FILA:-}" ] && ! apanhar; do
	espera=$((SECONDS - inicio))
	if [ "$espera" -ge "$maximo" ]; then
		if [ "$maximo" -ge 60 ]; then
			echo "fila: $((maximo / 60)) min à espera, corre fora da fila" >&2
		else
			echo "fila: $maximo s à espera, corre fora da fila" >&2
		fi
		fora_da_fila=1
		break
	fi
	if [ $((SECONDS - ultimo_aviso)) -ge "$aviso" ]; then
		echo "fila: $(a_correr) a correr, à espera há $espera s" >&2
		ultimo_aviso=$SECONDS
	fi
	sleep "$passo"
done
# Com vaga tomada, o que correr daqui para baixo sabe que já está na fila (#245).
# Fora da fila (tempo limite) não há vaga, por isso não se exporta.
[ -n "$fora_da_fila" ] || export METODO_NA_FILA=1

# Árvore limpa antes de correr: o hash é o do que se verifica (spec 033, US3).
arvore=
if git rev-parse --git-dir >/dev/null 2>&1 && [ -z "$(git status --porcelain 2>/dev/null)" ]; then
	arvore=$(git rev-parse 'HEAD^{tree}' 2>/dev/null || true)
fi

"$@"
codigo=$?

if [ "$codigo" -eq 0 ] && [ -n "$arvore" ]; then
	git_dir=$(git rev-parse --absolute-git-dir 2>/dev/null) &&
		printf '%s\n' "$arvore" >"$git_dir/metodo-verificado" 2>/dev/null
fi
exit "$codigo"
