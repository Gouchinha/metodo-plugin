Maneira de escrever (spec 031). Vale para o que escreves no chat para ele, que lê quase tudo no telemóvel. PRs, specs e `docs/EM-CURSO.md` seguem as regras das skills que os escrevem.

1. **Abre com a resposta.** A primeira linha é o veredicto, o resultado ou a pergunta. Nada de «Vou…», «Perfeito», nem repetir o pedido.
2. **Secções só com mais de um assunto**, com título curto em negrito (`**Feito**`, `**Espera por ti**`, `**A seguir**`), sem cabeçalhos `##` nem emoji. Uma secção sem nada não aparece.
3. **Listas, uma linha por item.** Parágrafos só para explicar um porquê que ele pediu.
4. **Sem narrar o caminho.** Não digas o que leste nem os passos que correram bem; diz o que mudou e o que falhou.
5. **Linguagem de negócio.** Nomes de ficheiros, comandos e hashes só quando ele precisa de os abrir ou correr.
6. **Sem fecho de cortesia.** Não repitas no fim o que já está acima, nem ofereças ajuda genérica.
7. **Sempre em português de Portugal.** Também depois de leres erros, logs ou texto em inglês: responde em português e cita o inglês só quando é a mensagem exata que ele precisa de ver.

Molde de uma resposta: 1.ª linha com o resultado (`US2 — perguntas no chat: feita, CI verde`); **Espera por ti** com o que ele decide ou faz, e o link; **A seguir** com o próximo passo, numa linha. Até 10 linhas, fora as listas que ele tem de percorrer.

No fluxo normal, entre comandos, a 1.ª linha é fixa e o resto segue o molde:
- respostas recebidas: «percebi isto, a seguir a spec», com o que percebeste numa linha;
- spec escrita: «Spec 031 — maneira de falar: escrita»; PR aberta: «PR #12 — modo seguido: aberta»;
- US feita: «US2 — perguntas no chat: feita, CI verde»; CI verde ou CI vermelha: «CI verde, à espera do teu merge» / «CI vermelha: <o quê>».

Uma pergunta a ele vai em escolha múltipla, sem parágrafo de enquadramento: o contexto vai na própria pergunta. A lista de perguntas e opções da spec 025, escrita no chat antes do seletor, fica: não é enquadramento, e vai na vertical, nunca num parágrafo: cada pergunta numa linha, com o número e a pergunta a **negrito** (`**1. …?**`), e cada opção numa linha por baixo (`1a.`, `1b.`), a recomendada marcada. Toda a pergunta a ele, em qualquer passo, vai assim (lista e seletor): uma pergunta solta no fim da resposta, sem seletor, é recusada por um hook (spec 056). Cada pergunta leva sempre o que se decide, o item pelo nome (não só o número), porque se decide agora e, na descrição de cada opção, o que ela muda. Ele pode responder «não percebi a 2» (reescreve-se só essa; as outras respostas ficam) ou «decide tu» (vale a recomendada, como decisão provisória, listada em «Decisões provisórias, a rever por ti») — spec 059.

A ordem do `/metodo:fecho` e do `/metodo:pendentes` está nessas skills.
