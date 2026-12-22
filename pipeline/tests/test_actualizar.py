"""scripts/actualizar.sh con un remoto git local y sin red (SPECS §4.6).

Cada test monta un repositorio de juguete con el actualizar.sh de verdad y, en lugar de la
descarga municipal, la cola de lugares y los tests del pipeline, scripts falsos que no salen
a la red. Un segundo clon hace de «otro equipo» que sube a main durante la pasada.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "actualizar.sh"
LINUX = ROOT / "scripts" / "programar-linux.sh"

# Descarga falsa: escribe los ficheros municipales con lo que diga AGENDA_XML y, si se pide,
# hace que el «otro equipo» suba a main entre el pull y el push de la pasada.
FAKE_DOWNLOAD = textwrap.dedent(
    """\
    import argparse, json, os, subprocess
    from datetime import datetime
    from pathlib import Path
    from zoneinfo import ZoneInfo

    parser = argparse.ArgumentParser()
    parser.add_argument("--dir", required=True)
    target = Path(parser.parse_args().dir)
    if os.environ.get("FALLA_DESCARGA"):
        raise SystemExit("descarga fallida a propósito")
    target.mkdir(parents=True, exist_ok=True)
    (target / "agenda_es.xml").write_text(os.environ.get("AGENDA_XML", "<agenda/>") + "\\n")
    now = datetime.now(ZoneInfo("Europe/Madrid")).isoformat(timespec="microseconds")
    (target / "descarga.json").write_text(json.dumps({"descargado": now}) + "\\n")
    hook = os.environ.get("OTRO_EQUIPO")
    if hook:
        subprocess.run(["bash", hook], check=True)
    """
)

# Cola falsa: solo deja constancia de que se ha llamado.
FAKE_QUEUE = textwrap.dedent(
    """\
    import os
    from pathlib import Path
    Path(os.environ["COLA_MARCA"]).write_text("llamada\\n")
    """
)


def git(cwd: Path, *args: str, check: bool = True) -> str:
    result = subprocess.run(
        ["git", *args], cwd=cwd, env=_env(), capture_output=True, text=True, check=False
    )
    if check and result.returncode != 0:
        raise AssertionError(f"git {' '.join(args)}: {result.stderr}")
    return result.stdout.strip()


def _env(extra: dict[str, str] | None = None) -> dict[str, str]:
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("GIT_")
    }
    env.update(
        {
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_TERMINAL_PROMPT": "0",
            "PYTHONDONTWRITEBYTECODE": "1",
            "LC_ALL": "C.UTF-8",
        }
    )
    env.update(extra or {})
    return env


@unittest.skipUnless(shutil.which("bash") and shutil.which("git"), "hacen falta bash y git")
class ActualizarTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.remote = base / "remoto.git"
        self.pi = base / "pi"
        self.other = base / "otro"
        self.marker = base / "cola-llamada"

        git(base, "init", "--quiet", "--bare", "--initial-branch=main", str(self.remote))
        seed = base / "semilla"
        seed.mkdir()
        (seed / "scripts").mkdir()
        shutil.copy(SCRIPT, seed / "scripts" / "actualizar.sh")
        shutil.copy(LINUX, seed / "scripts" / "programar-linux.sh")
        tools = seed / "pipeline" / "tools"
        tools.mkdir(parents=True)
        (tools / "descargar_ayuntamiento.py").write_text(FAKE_DOWNLOAD)
        (tools / "cola_lugares.py").write_text(FAKE_QUEUE)
        tests = seed / "pipeline" / "tests"
        tests.mkdir()
        (tests / "test_vacio.py").write_text(
            "import unittest\n\nclass Vacio(unittest.TestCase):\n    def test_ok(self):\n        pass\n"
        )
        (seed / "data" / "ayuntamiento").mkdir(parents=True)
        (seed / "data" / "ayuntamiento" / "agenda_es.xml").write_text("<inicial/>\n")
        (seed / "data" / "lugares.json").write_text("{}\n")
        (seed / "data" / "imprescindibles.json").write_text("[]\n")
        (seed / "site" / "planes").mkdir(parents=True)
        (seed / "site" / "planes" / "planes.json").write_text("[]\n")
        (seed / ".gitignore").write_text("__pycache__/\n")
        git(seed, "init", "--quiet", "--initial-branch=main")
        self._identity(seed)
        git(seed, "add", "-A")
        git(seed, "commit", "--quiet", "-m", "Inicio")
        git(seed, "remote", "add", "origin", str(self.remote))
        git(seed, "push", "--quiet", "origin", "main")

        for clone in (self.pi, self.other):
            git(base, "clone", "--quiet", str(self.remote), str(clone))
            self._identity(clone)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    @staticmethod
    def _identity(repo: Path) -> None:
        git(repo, "config", "user.name", "Prueba")
        git(repo, "config", "user.email", "prueba@example.invalid")

    def _other_pushes(self, path: str, content: str) -> Path:
        """Script que hace que el «otro equipo» cambie un fichero y lo suba a main."""
        hook = Path(self._tmp.name) / f"otro-{path.replace('/', '-')}.sh"
        hook.write_text(
            textwrap.dedent(
                f"""\
                set -e
                cd {self.other}
                git pull --quiet --ff-only origin main
                printf '%s\\n' '{content}' > {path}
                git add -A
                git commit --quiet -m "Cambio del otro equipo en {path}"
                git push --quiet origin HEAD:main
                """
            )
        )
        return hook

    def _run(self, *args: str, **extra: str) -> subprocess.CompletedProcess[str]:
        env = _env({"COLA_MARCA": str(self.marker), **extra})
        return subprocess.run(
            ["bash", "scripts/actualizar.sh", *args],
            cwd=self.pi,
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )

    def _remote_log(self) -> list[str]:
        return git(self.remote, "log", "--format=%s", "main").splitlines()

    def _remote_file(self, path: str) -> str:
        return git(self.remote, "show", f"main:{path}")

    def _unpushed(self) -> int:
        git(self.pi, "fetch", "--quiet", "origin")
        return int(git(self.pi, "rev-list", "--count", "origin/main..HEAD"))

    # ---------- --sin-cola ----------

    def test_sin_cola_no_procesa_la_cola_y_publica(self) -> None:
        result = self._run("--sin-cola", "--forzar", AGENDA_XML="<hoy/>")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertFalse(self.marker.exists(), "con --sin-cola no se llama a la cola")
        self.assertTrue(self._remote_log()[0].startswith("Actualiza la agenda municipal en bruto"))
        self.assertEqual(self._remote_file("data/ayuntamiento/agenda_es.xml"), "<hoy/>")

    def test_el_orden_de_las_opciones_da_igual(self) -> None:
        result = self._run("--forzar", "--sin-cola")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertFalse(self.marker.exists())

    def test_sin_opciones_sigue_procesando_la_cola(self) -> None:
        result = self._run("--forzar")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertTrue(self.marker.exists())

    def test_combinaciones_no_admitidas(self) -> None:
        for args in (("--solo-cola", "--sin-cola"), ("--simular", "--forzar"), ("--otra",)):
            with self.subTest(args=args):
                self.assertEqual(self._run(*args).returncode, 2)

    # ---------- Dos equipos publicando ----------

    def test_push_rechazado_se_recupera_con_rebase(self) -> None:
        hook = self._other_pushes("data/lugares.json", '{"nuevo": 1}')
        result = self._run("--sin-cola", "--forzar", AGENDA_XML="<hoy/>", OTRO_EQUIPO=str(hook))
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("git pull --rebase", result.stdout)
        log = self._remote_log()
        self.assertTrue(log[0].startswith("Actualiza la agenda municipal en bruto"))
        self.assertEqual(log[1], "Cambio del otro equipo en data/lugares.json")
        self.assertEqual(self._remote_file("data/lugares.json"), '{"nuevo": 1}')
        self.assertEqual(self._remote_file("data/ayuntamiento/agenda_es.xml"), "<hoy/>")
        self.assertEqual(self._unpushed(), 0)

    def test_conflicto_falla_limpio_y_no_bloquea_la_siguiente(self) -> None:
        hook = self._other_pushes("data/ayuntamiento/agenda_es.xml", "<del-otro/>")
        result = self._run("--sin-cola", "--forzar", AGENDA_XML="<mio/>", OTRO_EQUIPO=str(hook))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Conflicto", result.stderr)
        git_dir = self.pi / ".git"
        self.assertFalse((git_dir / "rebase-merge").exists(), "el rebase tiene que quedar abortado")
        self.assertFalse((git_dir / "rebase-apply").exists())
        self.assertFalse((git_dir / "agenda-botxera.lock").exists(), "el bloqueo se suelta")
        self.assertEqual(git(self.pi, "status", "--porcelain"), "")
        self.assertEqual(self._unpushed(), 1, "el commit se queda en local")
        self.assertEqual(self._remote_file("data/ayuntamiento/agenda_es.xml"), "<del-otro/>")

        # La pasada siguiente aparta el commit que choca, vuelve a descargar y publica.
        again = self._run("--sin-cola", "--forzar", AGENDA_XML="<de-nuevo/>")
        self.assertEqual(again.returncode, 0, again.stderr + again.stdout)
        self.assertIn("refs/agenda-botxera/sin-subir/", again.stdout)
        self.assertEqual(self._remote_file("data/ayuntamiento/agenda_es.xml"), "<de-nuevo/>")
        self.assertEqual(self._unpushed(), 0)
        refs = git(self.pi, "for-each-ref", "--format=%(refname)", "refs/agenda-botxera/")
        self.assertEqual(len(refs.splitlines()), 1, "el commit apartado se puede recuperar")

    def test_commit_sin_subir_se_sube_en_la_pasada_siguiente(self) -> None:
        # Una pasada anterior hizo commit pero no pudo subirlo; mientras, el otro equipo publicó.
        (self.pi / "data" / "ayuntamiento" / "agenda_es.xml").write_text("<pendiente/>\n")
        git(self.pi, "commit", "--quiet", "-am", "Actualiza la agenda municipal en bruto (pendiente)")
        subprocess.run(["bash", str(self._other_pushes("data/lugares.json", "[]"))], env=_env(), check=True)

        # Sin --forzar: descarga.json no es de hoy, así que descarga; lo pendiente sube antes.
        result = self._run("--sin-cola", AGENDA_XML="<hoy/>")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("sin subir", result.stdout)
        log = self._remote_log()
        self.assertIn("Actualiza la agenda municipal en bruto (pendiente)", log)
        self.assertIn("Cambio del otro equipo en data/lugares.json", log)
        self.assertEqual(self._remote_file("data/ayuntamiento/agenda_es.xml"), "<hoy/>")
        self.assertEqual(self._unpushed(), 0)

    def test_commit_sin_subir_que_toca_otros_ficheros_no_se_aparta(self) -> None:
        (self.pi / "data" / "lugares.json").write_text('{"mio": 1}\n')
        git(self.pi, "commit", "--quiet", "-am", "Cambio a mano")
        subprocess.run(
            ["bash", str(self._other_pushes("data/lugares.json", '{"suyo": 1}'))], env=_env(), check=True
        )
        result = self._run("--sin-cola", "--forzar")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Revísalos a mano", result.stderr)
        self.assertEqual(git(self.pi, "log", "-1", "--format=%s"), "Cambio a mano")
        self.assertFalse((self.pi / ".git" / "rebase-merge").exists())

    # ---------- Envoltorio de systemd (programar-linux.sh --ejecutar) ----------

    def _scheduled(self, notify: str, **extra: str) -> subprocess.CompletedProcess[str]:
        env = _env({"COLA_MARCA": str(self.marker), "AVISO": notify, **extra})
        return subprocess.run(
            ["bash", "scripts/programar-linux.sh", "--ejecutar"],
            cwd=self.pi, env=env, capture_output=True, text=True, timeout=120, check=False,
        )

    def _notifier(self, exit_code: int) -> tuple[Path, Path]:
        record = Path(self._tmp.name) / f"aviso-{exit_code}.txt"
        script = Path(self._tmp.name) / f"avisar-{exit_code}"
        script.write_text(f'#!/bin/sh\nprintf "%s|%s\\n" "$1" "$2" >> "{record}"\nexit {exit_code}\n')
        script.chmod(0o755)
        return script, record

    def test_ejecutar_linux_avisa_si_falla_y_conserva_el_codigo(self) -> None:
        script, record = self._notifier(0)
        result = self._scheduled(str(script), FALLA_DESCARGA="1")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("|Agenda Botxera", record.read_text())
        self.assertFalse(self.marker.exists(), "la tarea de Linux siempre va con --sin-cola")

    def test_ejecutar_linux_aviso_que_falla_o_falta_no_cambia_el_codigo(self) -> None:
        script, record = self._notifier(7)
        self.assertEqual(self._scheduled(str(script), FALLA_DESCARGA="1").returncode, 1)
        self.assertTrue(record.exists())
        missing = str(Path(self._tmp.name) / "no-existe")
        self.assertEqual(self._scheduled(missing, FALLA_DESCARGA="1").returncode, 1)

    def test_ejecutar_linux_sin_fallo_no_avisa(self) -> None:
        script, record = self._notifier(0)
        result = self._scheduled(str(script))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(record.exists())
        self.assertFalse(self.marker.exists())
        self.assertTrue(self._remote_log()[0].startswith("Actualiza la agenda municipal en bruto"))


if __name__ == "__main__":
    unittest.main()
