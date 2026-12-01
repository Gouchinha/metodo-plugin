# Escolhas globais do método (spec 038)

Valem em todos os repos e sessões, abaixo da sessão, da variável de ambiente
`METODO_<CHAVE>` e do `docs/escolhas.md` do repo. Uma linha por escolha:
`- <chave>: <valor> — <data>, <porquê>`. Sem valores de fábrica: a sugestão
vive no catálogo (`escolhas.py catalogo`) e só se pergunta onde falta valor.
Escreve-se com `escolhas.py guardar <chave> <valor> --global`, não à mão.

`modo`, `merge` e `ronda` não ficam aqui: escolhem-se uma vez, no lançador, em
cada lançamento (decisão dele, 2026-12-01). Só se guardam se ele o pedir.

- pr: unica — 2026-12-01, dito por ele, 2026-12-01
