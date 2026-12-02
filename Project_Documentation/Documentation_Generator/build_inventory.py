from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT_FILE = ROOT / "Project_Documentation" / "Project_File_Inventory.txt"

DESCRIPTIONS = {
    "app/main.py": ("Application Entry Point", "Active Python Source", "Yes", "Main entry point for web app + camera lifecycle + stdlib logging"),
    "app/server.py": ("Standalone Flask API Server", "Active Python Source", "Yes", "Port 5000 REST API for embeddings, registration, attendance"),
    "app/core/constants.py": ("Shared Constants", "Active Python Source", "Yes", "ExitStatus enum (SUCCESS / FAILURE)"),
    "app/core/metadata.py": ("Application Metadata", "Active Python Source", "Yes", "APP_NAME='ClassSync', APP_VERSION='0.5.0', app_meta dict"),
    "app/core/paths.py": ("Path Resolver", "Active Python Source", "Yes", "Resolves project root for source runs and PyInstaller builds"),
    "app/core/setup.py": ("First-Run Admin Setup", "Active Python Source", "Yes", "Interactive CLI prompt for creating initial administrator"),
    "app/database/database.py": ("SQLite Database Layer", "Active Python Source", "Yes", "Schema, migrations, PBKDF2/scrypt auth, CRUD, analytics"),
    "app/database/mockdb.py": ("Legacy Mock DB Stub", "Active Python Source", "Yes", "Early Flask/SQLite stub retained in app/database"),
    "app/frontend/app.py": ("Web Application Server", "Active Python Source", "Yes", "Port 8000 Flask web app, RBAC, MJPEG stream, UI APIs"),
    "app/frontend/templates/index.html": ("Single-Page Web UI", "Active Frontend Template", "Yes", "Complete HTML/CSS/JS frontend for all ClassSync views"),
    "app/vision/camera.py": ("Camera & Threading Engine", "Active Python Source", "Yes", "OpenCV capture thread, DeepFace AI thread, matching, MJPEG"),
    "app/vision/network.py": ("API HTTP Client", "Active Python Source", "Yes", "Service-authenticated HTTP client to port 5000 API"),
    "app/vision/recogination.py": ("Face Recognition Engine", "Active Python Source", "Yes", "DeepFace Facenet512 embedding extraction & cosine distance"),
    "tests/test_classsync_access.py": ("Automated Test Suite", "Test Source", "Yes", "9 unittest cases covering setup, RBAC, API, camera, DB"),
    "requirements.txt": ("Python Dependencies", "Build / Config", "Yes", "Pinned package list (Flask, DeepFace, OpenCV, etc.)"),
    "app.spec": ("PyInstaller Spec (App)", "Build / Config", "Yes", "Build specification for app/app.exe"),
    "server.spec": ("PyInstaller Spec (Server)", "Build / Config", "Yes", "Build specification for app/server.exe"),
    "compile.bat": ("Build & Run Script", "Build / Config", "Yes", "Windows batch script to run or compile executables"),
    "setup.bat": ("Environment Setup Script", "Build / Config", "Yes", "Creates .venv and installs requirements.txt"),
    "activate.bat": ("Venv Activation Script", "Build / Config", "Yes", "Activates .venv in Windows CMD"),
    ".gitignore": ("Git Ignore Rules", "Build / Config", "Yes", "Excludes .venv, logs, pycache, Release"),
    ".vscode/settings.json": ("VS Code Settings", "Build / Config", "Yes", "Editor/workspace configuration"),
}


def classify_file(rel: str, size: int):
    if rel in DESCRIPTIONS:
        return DESCRIPTIONS[rel]
    if rel.endswith("__init__.py"):
        return ("Python Package Marker", "Active Python Source", "Yes", "Package initialization marker (0 bytes)")
    if rel.startswith("CS_") and rel.endswith(".py"):
        return ("Legacy CLI Prototype", "Legacy Prototype", "No", "Excluded from appendix: superseded CLI prototype (Pydroid/school_data_8.db)")
    if rel.startswith("UI-REF/"):
        return ("Early UI / MySQL Reference", "Legacy Reference", "No", "Excluded from appendix: early MySQL/HTML reference prototype")
    if rel in {"index.html", "referenceUI.txt"}:
        return ("Early UI Draft", "Legacy Reference", "No", "Excluded from appendix: superseded root HTML/UI reference draft")
    if rel.endswith(".md"):
        return ("Project Specification / Doc", "Documentation", "No", "Excluded from code appendix: Markdown planning/architecture spec")
    if rel.endswith(".db"):
        return ("SQLite Database File", "Binary / Data", "No", "Excluded: binary SQLite database containing runtime/sample records & hashes")
    if rel.endswith((".jpg", ".jpeg", ".png")):
        return ("Image Asset", "Binary / Asset", "No", "Excluded: binary image asset (logos / sample photos)")
    if rel.endswith(".json"):
        return ("JSON Data / Mock Store", "Data File", "No", "Excluded: runtime/mock JSON data store (52KB embeddings/records)")
    if rel.endswith(".log"):
        return ("Runtime Log File", "Log Artifact", "No", "Excluded: generated timestamped execution log under resources/logs/")
    return ("Other Project File", "Other", "No", "Excluded: non-source project artifact")


def main():
    files = []
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(ROOT).as_posix()
        if any(part in {".git", ".venv", "__pycache__", "Release", "Project_Documentation"} for part in p.relative_to(ROOT).parts):
            continue
        files.append((rel, p.stat().st_size))

    lines = [
        "================================================================================",
        "CLASSSYNC (AISmartAS) - COMPLETE PROJECT FILE INVENTORY",
        "================================================================================",
        f"Project Root: {ROOT}",
        f"Total Source & Project Files Analyzed (excluding .git, .venv, Release, logs): {len(files)}",
        "",
        "Excluded Directories (Binary / Environment / Build / VCS):",
        "  - .git/          : Git version control repository metadata",
        "  - .venv/         : Python 3.12 virtual environment and installed third-party packages",
        "  - Release/       : Compiled PyInstaller distribution binaries and bundled assets",
        "  - __pycache__/   : Compiled Python bytecode caches (.pyc)",
        "  - Project_Documentation/ : Generated documentation deliverables directory",
        "",
        "--------------------------------------------------------------------------------",
        f"{'Relative Path':<44} | {'Size':>8} | {'Category':<23} | {'In PDF?':<7} | Purpose / Exclusion Reason",
        "-" * 140,
    ]
    for rel, size in files:
        purpose, cat, inc, reason = classify_file(rel, size)
        lines.append(f"{rel:<44} | {size:>8} | {cat:<23} | {inc:<7} | {purpose} — {reason}")

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {len(files)} entries to {OUT_FILE}")


if __name__ == "__main__":
    main()
