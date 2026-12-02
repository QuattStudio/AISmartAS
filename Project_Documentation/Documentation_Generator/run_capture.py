import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOC_DIR = ROOT / "Project_Documentation"
SCREENSHOTS_DIR = DOC_DIR / "Screenshots"
VENV_PY = ROOT / ".venv" / "Scripts" / "python.exe"
CHROME_EXE = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
CDP_SCRIPT = Path(__file__).resolve().parent / "capture_screenshots.mjs"

sys.path.insert(0, str(ROOT / "app"))
from database.database import DataBaseSystem  # noqa: E402


def wait_for_http(url: str, timeout: float = 25.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.5) as resp:
                if resp.status < 500:
                    return True
        except urllib.error.HTTPError as err:
            if err.code < 500:
                return True
        except Exception:
            time.sleep(0.3)
    return False


def main():
    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        temp_db = Path(tmp) / "doc_registration.db"
        shutil.copy2(ROOT / "resources" / "database" / "registration.db", temp_db)

        # Add a temporary doc admin account in the temp DB copy so we can sign in cleanly
        db = DataBaseSystem(path=temp_db)
        db.init()
        salt, pw_hash = db._new_secret_hash("DocAdmin#2026")
        with db.connect() as conn:
            conn.execute(
                """
                INSERT INTO administrators (name, email, phone, password_salt, password_hash, created_at)
                VALUES (?, ?, ?, ?, ?, datetime('now'))
                """,
                ("Doc Administrator", "docadmin@classsync.test", "9999999999", salt, pw_hash),
            )

        env = os.environ.copy()
        env["AISSMARTAS_DATABASE"] = str(temp_db)
        env["PYTHONUNBUFFERED"] = "1"

        server_proc = subprocess.Popen(
            [str(VENV_PY), str(ROOT / "app" / "server.py")],
            cwd=str(ROOT),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        main_proc = subprocess.Popen(
            [str(VENV_PY), str(ROOT / "app" / "main.py")],
            cwd=str(ROOT),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )

        chrome_proc = None
        try:
            if not wait_for_http("http://127.0.0.1:5000/api/attendance/today", timeout=20):
                raise RuntimeError("API server (port 5000) did not become ready")
            if not wait_for_http("http://127.0.0.1:8000/api/setup/status", timeout=25):
                raise RuntimeError("Web app (port 8000) did not become ready")

            chrome_user_dir = Path(tmp) / "chrome_profile"
            chrome_proc = subprocess.Popen(
                [
                    str(CHROME_EXE),
                    "--headless=new",
                    "--disable-gpu",
                    "--remote-debugging-port=9222",
                    f"--user-data-dir={chrome_user_dir}",
                    "--window-size=1440,900",
                    "about:blank",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

            if not wait_for_http("http://127.0.0.1:9222/json/version", timeout=15):
                raise RuntimeError("Chrome CDP (port 9222) did not become ready")

            try:
                res = subprocess.run(
                    ["node", str(CDP_SCRIPT), str(SCREENSHOTS_DIR), "http://127.0.0.1:8000", "http://127.0.0.1:9222"],
                    check=True,
                    capture_output=True,
                    text=True,
                )
                print(res.stdout)
            except subprocess.CalledProcessError as err:
                print("CDP stdout:", err.stdout)
                print("CDP stderr:", err.stderr)
                raise
        finally:
            if chrome_proc is not None:
                chrome_proc.kill()
                chrome_proc.wait(timeout=5)
            main_proc.terminate()
            server_proc.terminate()
            try:
                main_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                main_proc.kill()
            try:
                server_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server_proc.kill()


if __name__ == "__main__":
    main()
