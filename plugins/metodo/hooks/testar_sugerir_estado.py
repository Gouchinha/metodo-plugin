"""Testes do hook sugerir-estado.py (spec 062, US4).

Correr: python3 -m unittest discover -s plugins/metodo/hooks -p 'testar_*.py'
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sugerir-estado.py")


def correr(entrada, **env):
    return subprocess.run([sys.executable, HOOK], input=entrada, capture_output=True, text=True,
                          env={**os.environ, **env})


class SugerirEstado(unittest.TestCase):
    def transcript(self, horas):
        f = tempfile.NamedTemporaryFile(delete=False)
        f.close()
        self.addCleanup(os.unlink, f.name)
        t = time.time() - horas * 3600
        os.utime(f.name, (t, t))
        return f.name

    def entrada(self, caminho, source="resume"):
        return json.dumps({"source": source, "transcript_path": caminho})

    def test_parada_ha_muito_sugere(self):
        r = correr(self.entrada(self.transcript(30)))
        self.assertEqual(r.returncode, 0)
        self.assertIn("/metodo:estado", json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"])

    def test_recente_nao_diz_nada(self):
        self.assertEqual(correr(self.entrada(self.transcript(1))).stdout, "")

    def test_limite_por_ambiente(self):
        r = correr(self.entrada(self.transcript(1)), METODO_ESTADO_HORAS="0.5")
        self.assertIn("estado", r.stdout)

    def test_so_no_resume(self):
        self.assertEqual(correr(self.entrada(self.transcript(30), "startup")).stdout, "")

    def test_sem_transcript_ou_lixo(self):
        for e in (json.dumps({"source": "resume"}), self.entrada("/nao/existe"), "lixo"):
            r = correr(e)
            self.assertEqual((r.returncode, r.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
