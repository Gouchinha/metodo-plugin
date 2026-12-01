"""Testes do issues.py (spec 040): o formato de uma issue `ideia` (US2) e os
marcadores escondidos que dão idempotência (envio e migração).

Os valores esperados escrevem-se à mão, não se calculam com o próprio módulo.

Correr: python3 -m unittest discover -s plugins/metodo/hooks -p 'testar_*.py'
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import issues  # noqa: E402


class Titulo(unittest.TestCase):
    def test_texto_curto_fica_como_esta(self):
        self.assertEqual(issues.titulo("Ligar o auto-merge"), "Ligar o auto-merge")

    def test_texto_longo_corta_na_fronteira_de_palavra(self):
        texto = "um dois três quatro cinco seis sete oito nove dez onze doze treze catorze quinze dezasseis"
        self.assertEqual(issues.titulo(texto),
                         "um dois três quatro cinco seis sete oito nove dez onze doze treze catorze…")
        self.assertLessEqual(len(issues.titulo(texto)), 80)

    def test_palavra_gigante_corta_a_direito(self):
        t = issues.titulo("x" * 200)
        self.assertEqual(t, "x" * 79 + "…")

    def test_quebras_de_linha_e_espacos_juntam_se(self):
        self.assertEqual(issues.titulo("  uma\n  ideia   partida \n"), "uma ideia partida")

    def test_exatamente_no_limite_nao_leva_reticencias(self):
        self.assertEqual(issues.titulo("a" * 80), "a" * 80)


class CorpoDaIdeia(unittest.TestCase):
    def corpo(self, **kw):
        base = dict(texto="Ligar o auto-merge nos managers", data="2026-11-29", origem="app")
        base.update(kw)
        return issues.corpo_ideia(**base)

    def test_leva_o_texto_completo_a_data_e_a_origem(self):
        c = self.corpo()
        self.assertTrue(c.startswith("Ligar o auto-merge nos managers\n"))
        self.assertIn("Capturada em: 2026-11-29", c)
        self.assertIn("Origem: app", c)

    def test_texto_longo_vai_inteiro_no_corpo(self):
        longo = "palavra " * 40
        self.assertIn(longo.strip(), self.corpo(texto=longo))

    def test_anexos_ligam_para_docs_ideias(self):
        c = self.corpo(anexos=[("imagem 1", "2026-11-29-101010-1.webp"), ("vídeo 2", "2026-11-29-101010-2.mp4")])
        self.assertIn("[imagem 1](../blob/main/docs/ideias/2026-11-29-101010-1.webp)", c)
        self.assertIn("[vídeo 2](../blob/main/docs/ideias/2026-11-29-101010-2.mp4)", c)

    def test_sem_anexos_nao_ha_ligacoes(self):
        self.assertNotIn("docs/ideias/", self.corpo())

    def test_envio_leva_o_marcador_escondido(self):
        c = self.corpo(envio="3f2a")
        self.assertTrue(c.rstrip().endswith("<!-- envio: 3f2a -->"))

    def test_sem_envio_nao_leva_marcador(self):
        self.assertNotIn("<!--", self.corpo())


class Marcadores(unittest.TestCase):
    def test_le_o_id_do_envio(self):
        self.assertEqual(issues.marcador("texto\n\n<!-- envio: 3f2a-9 -->\n", "envio"), "3f2a-9")

    def test_le_a_origem_da_migracao(self):
        corpo = "x\n<!-- migrado: asdecopos/docs/ideias.md#ab12cd34ef -->"
        self.assertEqual(issues.marcador(corpo, "migrado"), "asdecopos/docs/ideias.md#ab12cd34ef")

    def test_sem_marcador_e_none(self):
        self.assertIsNone(issues.marcador("sem nada", "envio"))

    def test_marcador_de_outro_tipo_nao_conta(self):
        self.assertIsNone(issues.marcador("<!-- migrado: a#b -->", "envio"))

    def test_marcador_migrado_escreve_se_no_formato_da_spec(self):
        self.assertEqual(issues.marcador_migrado("claude-kit", "docs/ideias.md", "ab12cd34ef"),
                         "<!-- migrado: claude-kit/docs/ideias.md#ab12cd34ef -->")

    def test_hash_da_linha_e_estavel_e_ignora_espacos_nas_pontas(self):
        # sha1 de "- [2026-11-29] uma ideia" (conferido à mão com sha1sum)
        self.assertEqual(issues.hash_linha("  - [2026-11-29] uma ideia \n"), "c190692421")
        self.assertNotEqual(issues.hash_linha("outra"), issues.hash_linha("uma ideia"))


class AnexosLigados(unittest.TestCase):
    def test_nomes_ligados_no_corpo(self):
        corpo = "x [imagem 1](../blob/main/docs/ideias/a%201.webp) e [v](../blob/main/docs/ideias/b.mp4)."
        self.assertEqual(issues.anexos_ligados(corpo), {"a 1.webp", "b.mp4"})

    def test_ligacao_a_outra_pasta_nao_conta(self):
        self.assertEqual(issues.anexos_ligados("[x](../blob/main/docs/features/a.md)"), set())


if __name__ == "__main__":
    unittest.main()
