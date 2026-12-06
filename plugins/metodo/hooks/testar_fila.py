"""Testes da fila de verificação (fila.sh, spec 033 US1), com locks numa pasta de brincar.

Correr: python3 -m unittest discover -s plugins/metodo/hooks -p 'testar_*.py'
"""
import os
import shutil
import signal
import subprocess
import tempfile
import time
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
FILA = os.path.join(AQUI, "fila.sh")
# Um comando que fica à espera de um ficheiro `liberta` e deixa rasto de que arrancou.
ESPERA = 'touch "$1.arrancou"; while [ ! -e "$1.liberta" ]; do sleep 0.05; done'


class Fila(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.locks = os.path.join(self.tmp, "locks")
        os.mkdir(self.locks)
        self.filhos = []
        self.addCleanup(self.matar_todos)

    def matar_todos(self):
        for p in self.filhos:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                pass
            p.wait()

    def env(self, **extra):
        # Sem METODO_NA_FILA herdada: a suite pode correr dentro da fila (#245) e os testes da espera deixavam de esperar.
        base = {k: v for k, v in os.environ.items() if k != "METODO_NA_FILA"}
        env = dict(base, METODO_FILA_DIR=self.locks, METODO_VAGAS="2", METODO_FILA_PASSO="0.05")
        env.update({k: str(v) for k, v in extra.items()})
        return {k: v for k, v in env.items() if v != "None"}

    def lancar(self, *comando, cwd=None, **extra):
        p = subprocess.Popen(["bash", FILA, *comando], env=self.env(**extra), cwd=cwd or self.tmp,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                             start_new_session=True)
        self.filhos.append(p)
        return p

    def espera_a_espera(self, nome):
        return self.lancar("bash", "-c", ESPERA, "x", os.path.join(self.tmp, nome))

    def apareceu(self, nome, segundos=3):
        fim = time.time() + segundos
        caminho = os.path.join(self.tmp, nome + ".arrancou")
        while time.time() < fim:
            if os.path.exists(caminho):
                return True
            time.sleep(0.02)
        return False

    def libertar(self, nome):
        open(os.path.join(self.tmp, nome + ".liberta"), "w").close()

    def correr_aninhado(self, niveis, **extra):
        """fila.sh dentro de fila.sh (<niveis> vezes) a correr `echo dentro`; o tempo limite curto apanha a espera por si própria."""
        comando = ["bash", FILA] * (niveis - 1) + ["bash", "-c", "echo dentro; exit 7"]
        p = self.lancar(*comando, **extra)
        inicio = time.time()
        try:
            saida, _ = p.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            self.fail("a fila aninhada ficou à espera de uma vaga que o próprio antepassado tem (#245)")
        return p.returncode, saida.strip(), time.time() - inicio

    def test_fila_dentro_da_fila_com_uma_vaga_nao_espera_por_si_propria(self):
        codigo, saida, duracao = self.correr_aninhado(2, METODO_VAGAS=1, METODO_FILA_MAX=30)
        self.assertEqual((codigo, saida), (7, "dentro"))
        self.assertLess(duracao, 5)

    def test_tres_niveis_com_duas_vagas_nao_esperam(self):
        codigo, saida, duracao = self.correr_aninhado(3, METODO_VAGAS=2, METODO_FILA_MAX=30)
        self.assertEqual((codigo, saida), (7, "dentro"))
        self.assertLess(duracao, 5)

    def test_a_terceira_espera_que_uma_das_outras_saia(self):
        self.espera_a_espera("a")
        self.espera_a_espera("b")
        self.assertTrue(self.apareceu("a") and self.apareceu("b"))
        self.espera_a_espera("c")
        self.assertFalse(self.apareceu("c", 0.6), "com 2 vagas ocupadas, a 3.ª não devia arrancar")
        self.libertar("a")
        self.assertTrue(self.apareceu("c"), "ao sair uma, a 3.ª devia arrancar")

    def test_a_fila_e_da_maquina_nao_do_repo(self):
        for nome in ("r1", "r2"):
            repo = os.path.join(self.tmp, nome)
            os.mkdir(repo)
            self.lancar("bash", "-c", ESPERA, "x", os.path.join(self.tmp, nome), cwd=repo)
        self.assertTrue(self.apareceu("r1") and self.apareceu("r2"))
        outro = os.path.join(self.tmp, "r3")
        os.mkdir(outro)
        self.lancar("bash", "-c", ESPERA, "x", os.path.join(self.tmp, "r3"), cwd=outro)
        self.assertFalse(self.apareceu("r3", 0.6), "uma 3.ª verificação espera, seja de que repo for")

    def test_o_codigo_de_saida_do_comando_passa(self):
        for codigo in (0, 7):
            p = self.lancar("bash", "-c", f"exit {codigo}")
            self.assertEqual(p.wait(timeout=10), codigo)

    def test_ao_fim_da_espera_maxima_corre_na_mesma_e_avisa(self):
        self.espera_a_espera("a")
        self.espera_a_espera("b")
        self.assertTrue(self.apareceu("a") and self.apareceu("b"))
        p = self.lancar("bash", "-c", "echo correu", METODO_FILA_MAX=1)
        saida, erro = p.communicate(timeout=10)
        self.assertEqual(saida.strip(), "correu")
        self.assertIn("fila: 1 s à espera, corre fora da fila", erro)

    def test_enquanto_espera_diz_quantas_correm_e_ha_quanto_espera(self):
        self.espera_a_espera("a")
        self.espera_a_espera("b")
        self.assertTrue(self.apareceu("a") and self.apareceu("b"))
        p = self.lancar("true", METODO_FILA_AVISO=1)
        time.sleep(1.5)
        self.libertar("a")
        _, erro = p.communicate(timeout=10)
        self.assertRegex(erro, r"fila: 2 a correr, à espera há \d+ s")
        self.assertLessEqual(erro.count("fila:"), 3, "no máximo um aviso por intervalo")

    def test_um_processo_morto_com_o_lock_nao_bloqueia(self):
        pretas = self.lancar("bash", "-c", ESPERA, "x", os.path.join(self.tmp, "morta"), METODO_VAGAS=1)
        self.assertTrue(self.apareceu("morta"))
        os.killpg(pretas.pid, signal.SIGKILL)
        pretas.wait()
        p = self.lancar("bash", "-c", "echo viva", METODO_VAGAS=1)
        saida, _ = p.communicate(timeout=5)
        self.assertEqual(saida.strip(), "viva")

    def com_nucleos(self, n):
        """Uma pasta com um `nproc` falso, para as vagas por omissão."""
        pasta = os.path.join(self.tmp, f"bin{n}")
        os.makedirs(pasta, exist_ok=True)
        falso = os.path.join(pasta, "nproc")
        with open(falso, "w") as f:
            f.write(f"#!/bin/sh\necho {n}\n")
        os.chmod(falso, 0o755)
        return dict(PATH=pasta + os.pathsep + os.environ["PATH"], METODO_VAGAS=None)

    def test_por_omissao_as_vagas_sao_metade_dos_nucleos(self):
        extra = self.com_nucleos(6)  # 3 vagas
        for nome in ("a", "b", "c"):
            self.lancar("bash", "-c", ESPERA, "x", os.path.join(self.tmp, nome), **extra)
        self.assertTrue(all(self.apareceu(n) for n in ("a", "b", "c")))
        self.lancar("bash", "-c", ESPERA, "x", os.path.join(self.tmp, "d"), **extra)
        self.assertFalse(self.apareceu("d", 0.6), "com 6 núcleos há 3 vagas; a 4.ª espera")

    def test_com_um_nucleo_ha_pelo_menos_uma_vaga(self):
        extra = self.com_nucleos(1)
        self.lancar("bash", "-c", ESPERA, "x", os.path.join(self.tmp, "a"), **extra)
        self.assertTrue(self.apareceu("a"), "metade de 1 núcleo é 0, mas o mínimo é 1 vaga")
        self.lancar("bash", "-c", ESPERA, "x", os.path.join(self.tmp, "b"), **extra)
        self.assertFalse(self.apareceu("b", 0.6))


if __name__ == "__main__":
    unittest.main()
