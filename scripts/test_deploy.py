"""Exercise both launchers and real Compose interpolation without starting services."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class DeployTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "scripts").mkdir()
        for name in (".env.docker.example", "docker-compose.yml", "scripts/start.ps1", "scripts/start.sh"):
            if (ROOT / name).exists():
                shutil.copy(ROOT / name, self.root / name)
        self.env = self.root / ".env.docker"

    def compose(self, *, check=True):
        env = dict(os.environ, OPENAI_API_KEY="host-only", DATABASE_URL="unrelated")
        for name in ("POSTGRES_PASSWORD", "JWT_SECRET_KEY", "POSTGRES_DB", "POSTGRES_USER",
                     "FRONTEND_PORT", "BACKEND_PORT", "POSTGRES_PORT", "OUKI_READER_ENABLED"):
            env.pop(name, None)
        return subprocess.run(["docker", "compose", "--env-file", ".env.docker",
                               "config", "--format", "json"], cwd=self.root,
                              env=env, capture_output=True, text=True, check=check)

    def test_missing_secrets_fail_closed(self):
        for field in ("POSTGRES_PASSWORD", "JWT_SECRET_KEY"):
            with self.subTest(missing=field):
                settings = {"POSTGRES_PASSWORD": "a" * 64, "JWT_SECRET_KEY": "b" * 64}
                del settings[field]
                self.env.write_text("".join(f"{k}={v}\n" for k, v in settings.items()))
                failure = self.compose(check=False)
                self.assertNotEqual(failure.returncode, 0)
                self.assertIn(field, failure.stderr)

    def test_custom_database_settings(self):
        self.env.write_text("POSTGRES_USER=tester\nPOSTGRES_DB=stories\n"
                            "POSTGRES_PASSWORD=local-test\nJWT_SECRET_KEY=dummy\n")
        services = json.loads(self.compose().stdout)["services"]
        api = services["backend"]["environment"]
        self.assertEqual(api["DATABASE_URL"], "postgresql://tester:local-test@db:5432/stories")
        self.assertEqual(api["OUKI_READER_ENABLED"], "false")

    def check_launcher(self, command, name, flag):
        script = self.root / "scripts" / name
        self.assertTrue(script.exists(), name)
        args = [*command, str(script), flag]
        subprocess.run(args, cwd=self.root.parent, check=True)
        original = self.env.read_bytes()
        self.env.write_bytes(original + b"\n# manual settings\n")
        subprocess.run(args, cwd=self.root.parent, check=True)
        self.assertEqual(self.env.read_bytes(), original + b"\n# manual settings\n")
        services = json.loads(self.compose().stdout)["services"]
        db, api, web = (services[k] for k in ("db", "backend", "frontend"))
        db_env = db["environment"]
        config = api["environment"]
        password = db_env["POSTGRES_PASSWORD"]
        for secret in (password, config["JWT_SECRET_KEY"]):
            self.assertRegex(secret, "^[0-9a-f]{64}$")
        self.assertNotEqual(password, config["JWT_SECRET_KEY"])
        self.assertEqual(config["DATABASE_URL"], f"postgresql://postgres:{password}@db:5432/storyweave")
        self.assertEqual(config["OUKI_READER_ENABLED"], "true")
        self.assertFalse(any(k.endswith("_API_KEY") for k in config))
        for service in services.values():
            self.assertIn("healthcheck", service)
            self.assertNotIn("container_name", service)
            for port in service.get("ports", []):
                self.assertEqual(port["host_ip"], "127.0.0.1")
        self.assertEqual(web["ports"][0]["published"], "3001")
        self.assertEqual(web["depends_on"]["backend"]["condition"], "service_healthy")
        self.assertEqual(api["depends_on"]["db"]["condition"], "service_healthy")

    def test_production_template_requires_generated_secrets(self):
        source = ROOT / "deploy" / "production"
        for name in (".env.example", "docker-compose.yml", "scripts/init-env.sh"):
            shutil.copy(source / name, self.root / name)
        shutil.copy(self.root / ".env.example", self.env)
        self.assertNotEqual(self.compose(check=False).returncode, 0)
        shell = self.posix_shell()
        subprocess.run([shell, "scripts/init-env.sh"], cwd=self.root, check=True)
        shutil.copy(self.root / ".env", self.env)
        services = json.loads(self.compose().stdout)["services"]
        db = services["db"]["environment"]
        api = services["backend"]["environment"]
        self.assertRegex(db["POSTGRES_PASSWORD"], "^[0-9a-f]{64}$")
        self.assertRegex(api["JWT_SECRET_KEY"], "^[0-9a-f]{64}$")
        self.assertNotEqual(db["POSTGRES_PASSWORD"], api["JWT_SECRET_KEY"])
        self.assertFalse(any(k.endswith("_API_KEY") for k in api))
        self.assertEqual(json.loads(api["BACKEND_CORS_ORIGINS"]), ["https://ouki.example.com"])

    def test_powershell_start(self):
        shell = shutil.which("powershell") or shutil.which("pwsh")
        if not shell:
            self.skipTest("PowerShell unavailable")
        self.check_launcher([shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File"],
                            "start.ps1", "-InitOnly")

    def posix_shell(self):
        shell = shutil.which("bash")
        if os.name == "nt":
            shell = Path(shutil.which("git")).parents[1] / "bin" / "bash.exe"
        if not shell or not Path(shell).exists():
            self.skipTest("POSIX shell unavailable")
        return shell

    def test_sh_start(self):
        self.check_launcher([self.posix_shell()], "start.sh", "--init-only")


if __name__ == "__main__":
    unittest.main()
