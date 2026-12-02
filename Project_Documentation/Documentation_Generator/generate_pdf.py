import re
import textwrap
from pathlib import Path
from PIL import Image
from fpdf import FPDF
from fpdf.outline import OutlineSection

ROOT = Path(__file__).resolve().parents[2]
DOC_DIR = ROOT / "Project_Documentation"
SCREENSHOTS_DIR = DOC_DIR / "Screenshots"
DIAGRAMS_DIR = DOC_DIR / "Diagrams"
OUT_PDF = DOC_DIR / "Complete_Project_Documentation.pdf"

FONT_REG = r"C:\Windows\Fonts\segoeui.ttf"
FONT_BOLD = r"C:\Windows\Fonts\segoeuib.ttf"
FONT_ITALIC = r"C:\Windows\Fonts\segoeuii.ttf"
FONT_MONO = r"C:\Windows\Fonts\consola.ttf"
FONT_MONO_BOLD = r"C:\Windows\Fonts\consolab.ttf"

# Color Palette
NAVY = (15, 23, 42)
SLATE = (51, 65, 85)
MUTED = (100, 116, 139)
BLUE = (37, 99, 235)
TEAL = (13, 148, 136)
LIGHT_BG = (248, 250, 252)
CODE_BG = (246, 248, 250)
BORDER = (203, 213, 225)
CALLOUT_BG = (239, 246, 255)
WARN_BG = (255, 251, 235)
WARN_BORDER = (217, 119, 6)

# Syntax highlighting colors
SYN_DEFAULT = (36, 41, 47)
SYN_KW = (207, 34, 46)
SYN_STR = (10, 48, 105)
SYN_COMM = (110, 119, 129)
SYN_NUM = (5, 80, 174)
SYN_FUNC = (130, 80, 223)

PY_KEYWORDS = {
    "False", "None", "True", "and", "as", "assert", "async", "await", "break",
    "class", "continue", "def", "del", "elif", "else", "except", "finally",
    "for", "from", "global", "if", "import", "in", "is", "lambda", "nonlocal",
    "not", "or", "pass", "raise", "return", "try", "while", "with", "yield",
}


class DocPDF(FPDF):
    def __init__(self):
        super().__init__(orientation="P", unit="mm", format="A4")
        self.set_auto_page_break(auto=True, margin=16)
        self.add_font("SegoeUI", "", FONT_REG)
        self.add_font("SegoeUI", "B", FONT_BOLD)
        self.add_font("SegoeUI", "I", FONT_ITALIC)
        self.add_font("Consolas", "", FONT_MONO)
        self.add_font("Consolas", "B", FONT_MONO_BOLD)
        self.current_section = "ClassSync Technical Documentation"
        self.is_cover = False

    def header(self):
        if self.is_cover or self.page_no() == 1:
            return
        self.set_y(7)
        self.set_font("SegoeUI", "B", 8.5)
        self.set_text_color(*MUTED)
        self.cell(0, 5, "ClassSync (AISmartAS) — Complete Technical Project Documentation", align="L")
        self.set_font("SegoeUI", "I", 8.5)
        self.cell(0, 5, self.current_section, align="R", new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(*BORDER)
        self.set_line_width(0.25)
        self.line(self.l_margin, 13, self.w - self.r_margin, 13)
        self.set_y(16)

    def footer(self):
        if self.is_cover or self.page_no() == 1:
            return
        self.set_y(-12)
        self.set_draw_color(*BORDER)
        self.set_line_width(0.25)
        self.line(self.l_margin, self.h - 13.5, self.w - self.r_margin, self.h - 13.5)
        self.set_font("SegoeUI", "", 8.5)
        self.set_text_color(*MUTED)
        self.cell(0, 6, "Generated from actual project source code | v0.5.0", align="L")
        self.cell(0, 6, f"Page {self.page_no()} of {{nb}}", align="R")

    def chapter_title(self, num_str: str, title: str, orientation: str = "P", add_page_break: bool = True):
        if add_page_break:
            self.add_page(orientation=orientation)
        self.current_section = f"{num_str}. {title}"
        self.start_section(f"{num_str}. {title}", level=0)
        self.set_font("SegoeUI", "B", 10)
        self.set_text_color(*BLUE)
        self.cell(0, 6, f"CHAPTER {num_str}", new_x="LMARGIN", new_y="NEXT")
        self.set_font("SegoeUI", "B", 19)
        self.set_text_color(*NAVY)
        self.multi_cell(0, 9, title, new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(*BLUE)
        self.set_line_width(0.8)
        y = self.get_y() + 1.5
        self.line(self.l_margin, y, self.l_margin + 36, y)
        self.set_y(y + 5)

    def section_heading(self, title: str, level: int = 1):
        if self.get_y() > self.h - 32:
            self.add_page(orientation=self.cur_orientation)
        self.start_section(title, level=level)
        self.ln(2)
        size = 13.5 if level == 1 else 11.5
        self.set_font("SegoeUI", "B", size)
        self.set_text_color(*(NAVY if level == 1 else SLATE))
        self.multi_cell(0, 6.5, title, new_x="LMARGIN", new_y="NEXT")
        self.ln(1.5)

    def body_text(self, text: str):
        self.set_font("SegoeUI", "", 10)
        self.set_text_color(*SLATE)
        self.multi_cell(0, 5.4, text, new_x="LMARGIN", new_y="NEXT")
        self.ln(2)

    def bullet_list(self, items: list[str]):
        self.set_font("SegoeUI", "", 9.8)
        self.set_text_color(*SLATE)
        for item in items:
            if self.get_y() > self.h - 20:
                self.add_page(orientation=self.cur_orientation)
            x0 = self.l_margin
            self.set_x(x0 + 3)
            self.cell(5, 5.2, "•")
            self.multi_cell(self.w - self.r_margin - (x0 + 8), 5.2, item, new_x="LMARGIN", new_y="NEXT")
            self.ln(0.8)
        self.ln(1.5)

    def callout_box(self, title: str, body: str, warn: bool = False):
        bg = WARN_BG if warn else CALLOUT_BG
        border = WARN_BORDER if warn else BLUE
        if self.get_y() > self.h - 35:
            self.add_page(orientation=self.cur_orientation)
        x = self.l_margin
        w = self.w - self.l_margin - self.r_margin
        self.set_font("SegoeUI", "", 9.5)
        lines = self.multi_cell(w - 8, 5, body, dry_run=True, output="LINES")
        box_h = 10 + len(lines) * 5 + 3
        y = self.get_y()
        self.set_fill_color(*bg)
        self.set_draw_color(*border)
        self.set_line_width(0.4)
        self.rect(x, y, w, box_h, style="DF")
        self.set_fill_color(*border)
        self.rect(x, y, 1.5, box_h, style="F")
        self.set_xy(x + 4, y + 2.5)
        self.set_font("SegoeUI", "B", 10)
        self.set_text_color(*NAVY)
        self.cell(w - 8, 5.5, title, new_x="LMARGIN", new_y="NEXT")
        self.set_x(x + 4)
        self.set_font("SegoeUI", "", 9.5)
        self.set_text_color(*SLATE)
        self.multi_cell(w - 8, 5, body, new_x="LMARGIN", new_y="NEXT")
        self.set_y(y + box_h + 3)

    def add_table(self, headers: list[str], rows: list[list[str]], col_widths: list[float]):
        self.set_font("SegoeUI", "B", 9)
        self.set_fill_color(*NAVY)
        self.set_text_color(255, 255, 255)
        for h, cw in zip(headers, col_widths):
            self.cell(cw, 7, f" {h}", border=1, fill=True)
        self.ln()
        self.set_font("SegoeUI", "", 8.5)
        for r_idx, row in enumerate(rows):
            max_lines = 1
            for val, cw in zip(row, col_widths):
                lines = self.multi_cell(cw - 2, 4.4, str(val), dry_run=True, output="LINES")
                max_lines = max(max_lines, len(lines))
            row_h = max(5.6, max_lines * 4.2 + 1.6)
            if self.get_y() + row_h > self.h - 16:
                self.add_page(orientation=self.cur_orientation)
                self.set_font("SegoeUI", "B", 9)
                self.set_fill_color(*NAVY)
                self.set_text_color(255, 255, 255)
                for h, cw in zip(headers, col_widths):
                    self.cell(cw, 7, f" {h}", border=1, fill=True)
                self.ln()
                self.set_font("SegoeUI", "", 8.5)
            bg = LIGHT_BG if r_idx % 2 == 1 else (255, 255, 255)
            self.set_fill_color(*bg)
            self.set_text_color(*SLATE)
            self.set_draw_color(*BORDER)
            y0 = self.get_y()
            x0 = self.l_margin
            for val, cw in zip(row, col_widths):
                self.rect(x0, y0, cw, row_h, style="DF")
                self.set_xy(x0 + 1, y0 + 1)
                self.multi_cell(cw - 2, 4.4, str(val))
                x0 += cw
            self.set_y(y0 + row_h)
        self.ln(1.5)

    def add_figure(self, img_path: Path, title: str, caption: str, max_h: float = 125.0):
        if not img_path.exists():
            self.callout_box("Missing Image", f"Could not find {img_path}", warn=True)
            return
        with Image.open(img_path) as im:
            pw, ph = im.size
        avail_w = self.w - self.l_margin - self.r_margin
        scale = min(avail_w / pw, max_h / ph)
        draw_w = pw * scale
        draw_h = ph * scale
        needed = draw_h + 22
        if self.get_y() + needed > self.h - 16:
            self.add_page(orientation=self.cur_orientation)
        x = self.l_margin + (avail_w - draw_w) / 2
        y = self.get_y()
        self.set_draw_color(*BORDER)
        self.set_line_width(0.35)
        self.rect(x - 0.5, y - 0.5, draw_w + 1, draw_h + 1)
        self.image(str(img_path), x=x, y=y, w=draw_w, h=draw_h)
        self.set_y(y + draw_h + 2.5)
        self.set_font("SegoeUI", "B", 9.5)
        self.set_text_color(*NAVY)
        self.multi_cell(0, 5, title, align="C", new_x="LMARGIN", new_y="NEXT")
        self.set_font("SegoeUI", "I", 8.8)
        self.set_text_color(*MUTED)
        self.multi_cell(0, 4.5, caption, align="C", new_x="LMARGIN", new_y="NEXT")
        self.ln(3)

    def add_code_block(self, label: str, text: str, start_line: int = 1, lang: str = "python"):
        if self.get_y() > self.h - 28:
            self.add_page(orientation=self.cur_orientation)
        self.set_font("SegoeUI", "B", 9.2)
        self.set_text_color(*BLUE)
        self.cell(0, 5.5, label, new_x="LMARGIN", new_y="NEXT")

        w = self.w - self.l_margin - self.r_margin
        char_w = 1.55  # Consolas 7.5pt approx width in mm
        max_chars = max(72, int((w - 14) / char_w))
        raw_lines = text.splitlines()

        self.set_font("Consolas", "", 7.4)
        line_h = 3.7
        prev_apb = self.auto_page_break
        prev_bm = self.b_margin
        self.set_auto_page_break(False)

        try:
            for offset, raw_line in enumerate(raw_lines):
                ln_no = start_line + offset
                expanded = raw_line.replace("\t", "    ")
                wrapped = textwrap.wrap(
                    expanded,
                    width=max_chars,
                    replace_whitespace=False,
                    drop_whitespace=False,
                    break_long_words=True,
                    break_on_hyphens=False,
                ) or [""]

                for w_idx, segment in enumerate(wrapped):
                    if self.get_y() + line_h > self.h - 16:
                        self.add_page(orientation=self.cur_orientation)
                        self.set_font("SegoeUI", "I", 8)
                        self.set_text_color(*MUTED)
                        self.cell(0, 4.5, f"{label} (continued)", new_x="LMARGIN", new_y="NEXT")
                        self.set_font("Consolas", "", 7.4)

                    y = self.get_y()
                    self.set_fill_color(*CODE_BG)
                    self.rect(self.l_margin, y, w, line_h, style="F")

                    # Line number gutter
                    self.set_xy(self.l_margin + 1, y)
                    self.set_text_color(*MUTED)
                    gutter = f"{ln_no:4d} |" if w_idx == 0 else "     |"
                    self.cell(11, line_h, gutter)

                    # Syntax-highlighted segment
                    self._render_code_segment(self.l_margin + 12.5, y, segment, line_h, lang)
                    self.set_y(y + line_h)
        finally:
            self.set_auto_page_break(prev_apb, margin=prev_bm)

        self.ln(2.5)

    def _render_code_segment(self, x: float, y: float, seg: str, line_h: float, lang: str):
        self.set_xy(x, y)
        stripped = seg.lstrip()
        if lang == "python" and stripped.startswith("#"):
            self.set_text_color(*SYN_COMM)
            self.cell(0, line_h, seg)
            return
        if lang in {"html", "js"} and (stripped.startswith("//") or stripped.startswith("<!--")):
            self.set_text_color(*SYN_COMM)
            self.cell(0, line_h, seg)
            return
        if lang == "bat" and (stripped.upper().startswith("REM ") or stripped.startswith("@REM")):
            self.set_text_color(*SYN_COMM)
            self.cell(0, line_h, seg)
            return

        if lang == "python":
            token_re = re.compile(r'(""".*?"""|\'\'\'.*?\'\'\'|"(?:\\.|[^"])*"|\'(?:\\.|[^\'\\])*\'|#.*$|\b\d+(?:\.\d+)?\b|\b[A-Za-z_][A-Za-z0-9_]*\b)')
            pos = 0
            for m in token_re.finditer(seg):
                if m.start() > pos:
                    self.set_text_color(*SYN_DEFAULT)
                    self.write(line_h, seg[pos:m.start()])
                tok = m.group(0)
                if tok.startswith("#"):
                    self.set_text_color(*SYN_COMM)
                elif tok.startswith(('"', "'")):
                    self.set_text_color(*SYN_STR)
                elif tok[0].isdigit():
                    self.set_text_color(*SYN_NUM)
                elif tok in PY_KEYWORDS:
                    self.set_text_color(*SYN_KW)
                else:
                    self.set_text_color(*SYN_DEFAULT)
                self.write(line_h, tok)
                pos = m.end()
            if pos < len(seg):
                self.set_text_color(*SYN_DEFAULT)
                self.write(line_h, seg[pos:])
        else:
            self.set_text_color(*SYN_DEFAULT)
            self.cell(0, line_h, seg)


def read_slice(rel_path: str, start: int, end: int) -> str:
    lines = (ROOT / rel_path).read_text(encoding="utf-8", errors="replace").splitlines()
    return "\n".join(lines[start - 1 : end])


def slice_by_markers(rel_path: str, start_pat: str, end_pat: str) -> tuple[str, int, int]:
    lines = (ROOT / rel_path).read_text(encoding="utf-8", errors="replace").splitlines()
    start_idx = next(i for i, line in enumerate(lines) if start_pat in line)
    end_idx = next(i for i in range(start_idx, len(lines)) if end_pat in lines[i])
    return "\n".join(lines[start_idx : end_idx + 1]), start_idx + 1, end_idx + 1


def render_toc(pdf: DocPDF, outline: list[OutlineSection]):
    pdf.set_font("SegoeUI", "B", 18)
    pdf.set_text_color(*NAVY)
    pdf.cell(0, 10, "Table of Contents", new_x="LMARGIN", new_y="NEXT")
    pdf.set_draw_color(*BLUE)
    pdf.set_line_width(0.7)
    pdf.line(pdf.l_margin, pdf.get_y() + 1, pdf.l_margin + 35, pdf.get_y() + 1)
    pdf.ln(6)

    for sec in outline:
        if pdf.get_y() > pdf.h - 20:
            pdf.add_page()
        indent = sec.level * 6
        is_ch = sec.level == 0
        pdf.set_font("SegoeUI", "B" if is_ch else "", 9.8 if is_ch else 8.8)
        pdf.set_text_color(*(NAVY if is_ch else SLATE))
        pdf.set_x(pdf.l_margin + indent)
        title_w = pdf.w - pdf.l_margin - pdf.r_margin - indent - 18
        pdf.cell(title_w, 4.2 if is_ch else 3.6, sec.name[:85])
        pdf.set_font("SegoeUI", "B" if is_ch else "", 9.0)
        pdf.set_text_color(*BLUE if is_ch else MUTED)
        pdf.cell(18, 4.2 if is_ch else 3.6, str(sec.page_number), align="R", new_x="LMARGIN", new_y="NEXT")
        if is_ch:
            pdf.ln(0.2)


def main():
    pdf = DocPDF()
    pdf.alias_nb_pages()

    # =========================================================================
    # COVER PAGE
    # =========================================================================
    pdf.is_cover = True
    pdf.add_page()
    pdf.set_fill_color(*NAVY)
    pdf.rect(0, 0, pdf.w, 105, style="F")

    logo_path = ROOT / "resources" / "assets" / "class-sync-logo.jpeg"
    if logo_path.exists():
        pdf.image(str(logo_path), x=20, y=18, w=26)

    pdf.set_xy(52, 20)
    pdf.set_font("SegoeUI", "B", 11)
    pdf.set_text_color(147, 197, 253)
    pdf.cell(0, 6, "TECHNICAL PROJECT DOCUMENTATION & COMPLETE SOURCE CODE", new_x="LMARGIN", new_y="NEXT")
    pdf.set_x(52)
    pdf.set_font("SegoeUI", "B", 28)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(0, 13, "ClassSync", new_x="LMARGIN", new_y="NEXT")
    pdf.set_x(52)
    pdf.set_font("SegoeUI", "", 14)
    pdf.set_text_color(203, 213, 225)
    pdf.cell(0, 8, "AI-Powered Smart Attendance & Campus Identity System", new_x="LMARGIN", new_y="NEXT")

    pdf.set_xy(20, 120)
    pdf.set_font("SegoeUI", "B", 13)
    pdf.set_text_color(*NAVY)
    pdf.cell(0, 7, "Document Scope & Verification Summary", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    pdf.set_font("SegoeUI", "", 10.5)
    pdf.set_text_color(*SLATE)
    pdf.multi_cell(0, 6, (
        "This technical report provides a complete, source-verified analysis of the ClassSync "
        "(AISmartAS) application. Every architectural description, API specification, database schema, "
        "live application screenshot, screenshot-to-code mapping, and source-code listing in this "
        "document was extracted directly from the actual repository and live execution."
    ), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(6)

    meta_rows = [
        ["Application Name & Version", "ClassSync (AISmartAS) — v0.5.0 (app/core/metadata.py)"],
        ["Primary Stack", "Python 3.12, Flask 3.1.3, OpenCV 5.1, DeepFace 0.0.105 (Facenet512), SQLite3"],
        ["Architecture", "Two-Process Service: Web/Vision App (Port 8000) + REST API Server (Port 5000)"],
        ["Frontend", "Single-Page Web Application (HTML5 / CSS3 / Vanilla JS, 3,630 lines)"],
        ["Packaging", "PyInstaller 6.22.3 (app.spec -> app.exe, server.spec -> server.exe)"],
        ["Visual Documentation", "11 Live Application Screenshots + 4 Architecture & Flow Diagrams"],
        ["Source Code Appendix", "All 14 active Python/HTML source files + 8 build/test/config files (verbatim)"],
    ]
    pdf.add_table(["Attribute", "Verified Project Detail"], meta_rows, [55, 115])
    pdf.is_cover = False

    # =========================================================================
    # TABLE OF CONTENTS PLACEHOLDER
    # =========================================================================
    pdf.add_page()
    pdf.insert_toc_placeholder(render_toc, pages=1)

    # =========================================================================
    # CHAPTER 1: PROJECT INTRODUCTION, PURPOSE & OBJECTIVES
    # =========================================================================
    pdf.chapter_title("1", "Project Introduction, Purpose & Objectives", add_page_break=False)
    pdf.section_heading("1.1 Overview")
    pdf.body_text(
        "ClassSync (also referenced in environment variables and workspace naming as AISmartAS) is a "
        "local-first, AI-powered smart attendance management system designed for schools. It combines "
        "real-time webcam facial recognition (using OpenCV and DeepFace's Facenet512 model) with a "
        "role-based Flask web application and an authenticated SQLite persistence layer."
    )
    pdf.section_heading("1.2 Core Objectives")
    pdf.bullet_list([
        "Automated Contactless Student Attendance: Continuously detect faces from a live webcam feed, "
        "extract 512-dimensional facial embeddings, match them against enrolled students via cosine distance, "
        "and record daily attendance idempotently.",
        "Role-Based Staff Workspace: Provide distinct capabilities for unauthenticated kiosk/camera view, "
        "Teachers (4-digit PIN login for class-scoped student management and manual attendance), and the Main "
        "Administrator (email/password login for teacher registration, PIN resets, and system settings).",
        "Two-Step Face Enrollment: Separate live face capture (POST /api/scan) from authorized form "
        "submission (POST /api/enroll) so student/teacher records and 512-d embeddings are committed atomically.",
        "Privacy-Preserving Observability: Maintain asynchronous timestamped logs under resources/logs/ "
        "capturing HTTP timing, authentication outcomes, and camera state without logging PII, PINs, or embeddings.",
        "Standalone Windows Distribution: Support both source execution via .venv and frozen Windows "
        "executables (app/app.exe and app/server.exe) built with PyInstaller.",
    ])

    # =========================================================================
    # CHAPTER 2: TECHNOLOGIES & DEPENDENCIES
    # =========================================================================
    pdf.chapter_title("2", "Technologies, Dependencies & Build Environment")
    pdf.body_text(
        "The project runs on Python 3.12 inside a local virtual environment (.venv). All third-party "
        "dependencies are pinned in requirements.txt and compiled into Windows binaries via PyInstaller."
    )
    dep_rows = [
        ["Flask 3.1.3 / Werkzeug 3.1.9", "HTTP web server (port 8000), REST API server (port 5000), Jinja2 templates, sessions"],
        ["DeepFace 0.0.105", "Facial embedding extraction using Facenet512 (512-dimensional float32 vectors)"],
        ["opencv-contrib-python 5.1.0.95", "Webcam capture (VideoCapture), frame resizing, OpenCV face detection, MJPEG encoding"],
        ["retina-face 0.0.19", "Packaged in app.spec for DeepFace/vision runtime compatibility"],
        ["numpy 2.5.5 / pandas 3.1.1", "Vector math (dot product, L2 norms, cosine distance) and DeepFace data handling"],
        ["onnxruntime 1.32.0", "Neural network inference runtime for face recognition models"],
        ["requests 2.34.2", "Inter-process HTTP communication from app/vision/network.py to port 5000"],
        ["sqlite3 (stdlib)", "Embedded relational database (resources/database/registration.db) with FK constraints"],
        ["PyInstaller 6.22.3", "Freezes app/main.py and app/server.py into standalone Windows .exe binaries"],
    ]
    pdf.add_table(["Technology / Package", "Actual Role in ClassSync"], dep_rows, [62, 108])

    # =========================================================================
    # CHAPTER 3: DIRECTORY STRUCTURE & FILE INVENTORY
    # =========================================================================
    pdf.chapter_title("3", "Project Directory Structure & File Inventory")
    pdf.section_heading("3.1 Active Application Layout")
    pdf.body_text(
        "The production codebase lives under app/, with automated tests under tests/, runtime data/assets/logs "
        "under resources/, and Windows build/setup scripts at the repository root. Earlier CLI prototypes "
        "(CS_*.py) and early HTML/MySQL reference drafts (UI-REF/, root index.html) remain in the root "
        "for historical reference and are excluded from the active runtime."
    )
    inv_rows = [
        ["app/main.py", "Entry Point", "Initializes stdlib logging, first-run admin setup, camera, and Flask web app (port 8000)"],
        ["app/server.py", "API Server", "Standalone Flask API (port 5000) with X-ClassSync-Service HMAC middleware"],
        ["app/core/constants.py", "Core", "ExitStatus IntEnum (SUCCESS=0, FAILURE=1)"],
        ["app/core/metadata.py", "Core", "APP_NAME='ClassSync', APP_VERSION='0.5.0', app_meta dict"],
        ["app/core/paths.py", "Core", "project_root() & project_path() supporting source and frozen PyInstaller"],
        ["app/core/setup.py", "Core", "Interactive CLI wizard for creating the initial administrator account"],
        ["app/database/database.py", "Database", "DataBaseSystem: schema, migrations, hashing, RBAC auth, CRUD, analytics"],
        ["app/database/mockdb.py", "Database", "Legacy Flask/SQLite stub retained in app/database/"],
        ["app/frontend/app.py", "Frontend API", "Port 8000 Flask app: RBAC decorators, MJPEG stream, 20+ JSON endpoints"],
        ["app/frontend/templates/index.html", "Frontend UI", "Complete 3,630-line Single-Page Application (HTML/CSS/JS)"],
        ["app/vision/camera.py", "Vision", "Camera class: capture thread, AI loop, matching, attendance cache, MJPEG"],
        ["app/vision/network.py", "Vision", "Network HTTP client communicating with port 5000 using service token"],
        ["app/vision/recogination.py", "Vision", "FaceDetector, ReferenceEmbedding (Facenet512), cosine_distance()"],
        ["tests/test_classsync_access.py", "Tests", "9 unittest cases testing setup, RBAC, enrollment, removal, camera, API"],
        ["app.spec / server.spec / compile.bat", "Build", "PyInstaller specifications and Windows batch build/run script"],
    ]
    pdf.add_table(["Path", "Module", "Responsibility"], inv_rows, [55, 25, 90])

    pdf.section_heading("3.2 Excluded Files & Rationale")
    pdf.callout_box(
        "Source Code Appendix Exclusions (Documented in Project_File_Inventory.txt)",
        "• Binary & Runtime Artifacts: resources/database/registration.db, school_data.db, resources/assets/*.jpg/*.jpeg, "
        "Release/, .venv/, __pycache__/, and .git/ are excluded from the source appendix as non-text/binary/third-party artifacts.\n"
        "• Runtime Logs & Mock Data: resources/logs/*.log (46 session logs) and resources/database/mock.json (52 KB) are excluded.\n"
        "• Legacy Prototypes & Markdown Specs: Root CS_*.py (early CLI prototype), UI-REF/* (early MySQL/HTML draft), "
        "root index.html, referenceUI.txt, and *.md planning docs are classified in Project_File_Inventory.txt and excluded from the production code appendix.",
        warn=True,
    )

    # =========================================================================
    # CHAPTER 4: OVERALL SYSTEM ARCHITECTURE
    # =========================================================================
    pdf.chapter_title("4", "Overall System Architecture", orientation="P")
    pdf.add_figure(
        DIAGRAMS_DIR / "01_system_architecture.png",
        "Figure 4.1 — ClassSync Two-Process System Architecture",
        "Shows the Browser SPA, Process 1 (app/main.py: Web App + Vision + Core), Process 2 (app/server.py: Service-Authenticated API), and SQLite storage.",
        max_h=116.0,
    )
    pdf.body_text(
        "ClassSync is architected as two cooperating Python/Flask processes sharing a single SQLite database "
        "(resources/database/registration.db). Process 2 (app/server.py, port 5000) acts as the dedicated "
        "API server for embeddings retrieval, registration, and camera-submitted attendance. Process 1 "
        "(app/main.py, port 8000) runs the user-facing Flask web application (app/frontend/app.py) and the "
        "multi-threaded OpenCV/DeepFace vision engine (app/vision/camera.py). When the standalone API server "
        "is not running, camera.set_local_backend() provides seamless in-process fallback callbacks directly "
        "to DataBaseSystem."
    )

    # =========================================================================
    # CHAPTER 5: COMPONENT-BY-COMPONENT EXPLANATIONS
    # =========================================================================
    pdf.chapter_title("5", "Component-by-Component Explanations", orientation="P")
    comp_items = [
        ("5.1 Core Infrastructure (app/core/ & stdlib logging)",
         "• paths.py: Resolves project_root() dynamically whether running from source (parents[2]) or a frozen "
         "PyInstaller executable (checking sys.executable parent folders for resources/).\n"
         "• Built-in logging: Standard Python logging configured via configure_logging() in app/main.py and "
         "app/server.py using logging.FileHandler (timestamped logs under resources/logs/) and "
         "logging.StreamHandler; modules obtain loggers via logging.getLogger(__name__).\n"
         "• setup.py: run_initial_admin_setup() checks database.setup_status(); if no administrator exists, it "
         "prompts interactively in the terminal for name, email, 10-digit phone, and 8-128 char password."),
        ("5.2 Database Layer (app/database/database.py)",
         "• DataBaseSystem manages all SQLite connections with PRAGMA foreign_keys = ON and automatic schema "
         "creation/migration in init().\n"
         "• Provides salted password/PIN hashing (_new_secret_hash using PBKDF2-HMAC-SHA256 at 310,000 iterations "
         "or scrypt), constant-time verification, per-IP/role brute-force lockouts, student & teacher CRUD, "
         "idempotent daily attendance marking, and historical attendance analytics."),
        ("5.3 Vision Subsystem (app/vision/)",
         "• recogination.py: Wraps DeepFace.represent(model_name='Facenet512', detector_backend='opencv', align=True) "
         "and implements cosine_distance() for 512-d float32 vectors.\n"
         "• camera.py: Orchestrates CameraCaptureThread and DeepFaceThread, maintains thread-safe _frame and _faces "
         "buffers, enforces a 0.30 cosine distance threshold, deduplicates daily attendance submissions, and renders "
         "annotated JPEG frames for /video_feed.\n"
         "• network.py: Sends authenticated HTTP requests to 127.0.0.1:5000 using the X-ClassSync-Service header."),
        ("5.4 Standalone API Server (app/server.py)",
         "• Exposes /api/registration (POST), /api/students/embeddings (GET), /api/attendance (POST), and "
         "/api/attendance/today (GET, returns 401 directing clients to the teacher web session).\n"
         "• Enforces hmac.compare_digest() on X-ClassSync-Service for internal camera routes."),
        ("5.5 Web Frontend & Routes (app/frontend/app.py & templates/index.html)",
         "• Serves the single-page application across 11 client-side routes (/, /camera, /attendance, /dashboard, "
         "/manual-attendance, /teacher-attendance, /students, /teachers, /analytics, /register, /settings).\n"
         "• Implements session cookies (HttpOnly, SameSite=Lax), @role_required('admin', 'teacher'), 5-attempt "
         "login rate limiting, 600s pending_scans buffer, and 20+ JSON endpoints."),
    ]
    for title, desc in comp_items:
        pdf.section_heading(title)
        pdf.body_text(desc)

    # =========================================================================
    # CHAPTER 6: EXECUTION, INITIALIZATION & THREADING FLOW
    # =========================================================================
    pdf.chapter_title("6", "Execution, Initialization & Multi-Threading Flow", orientation="P")
    pdf.add_figure(
        DIAGRAMS_DIR / "02_execution_and_threading_flow.png",
        "Figure 6.1 — Startup Sequence, Multi-Threading & Real-Time Recognition Pipeline",
        "Illustrates main.py initialization, CameraCaptureThread, DeepFaceThread, MJPEG streaming, and two-step scan enrollment.",
        max_h=116.0,
    )
    pdf.body_text(
        "When app/main.py executes, it configures Python's built-in logging via configure_logging(), verifies that an administrator account exists "
        "via run_initial_admin_setup(database), opens OpenCV VideoCapture(0) at 640x480 with buffer size 1, "
        "and spawns two daemon threads: CameraCaptureThread (continuously reading frames into self._frame) and "
        "DeepFaceThread (downscaling frames by 0.5x, running Facenet512 inference under _recognition_lock, "
        "matching against known_db, and scheduling asynchronous attendance submissions). Finally, Flask runs "
        "threaded=True on 127.0.0.1:8000."
    )

    # =========================================================================
    # CHAPTER 7: ALGORITHMS & IMPLEMENTATION DETAILS
    # =========================================================================
    pdf.chapter_title("7", "Important Algorithms & Implementation Details", orientation="P")
    pdf.section_heading("7.1 Facenet512 Embedding & Cosine Distance Matching")
    pdf.body_text(
        "Face recognition uses DeepFace's Facenet512 model with the OpenCV detector backend and facial alignment "
        "enabled. Each detected face (filtered by face_confidence > 0.5, width > 20, height > 20) yields a "
        "512-dimensional float32 vector. Matching in Camera._match_face() computes the cosine distance between "
        "the live embedding and every enrolled student's stored 512-d vector:\n"
        "  cosine_distance(a, b) = 1.0 - (dot(a, b) / (||a|| * ||b||))\n"
        "A match is accepted only when the minimum distance is strictly below self._threshold (0.30)."
    )
    pdf.section_heading("7.2 Idempotent Attendance & Retry Cooldown")
    pdf.body_text(
        "To prevent duplicate API/database writes while a student stands in front of the camera across "
        "multiple frames per second, Camera._schedule_attendance() tracks a tuple key (person_type, person_id, "
        "YYYY-MM-DD) in three thread-safe structures under _attendance_lock: _attendance_recorded (already "
        "submitted today), _attendance_pending (currently in flight on a background thread), and "
        "_attendance_last_attempt (enforcing a 5-second cooldown before retrying failed submissions)."
    )
    pdf.section_heading("7.3 Cryptographic Hashing & Brute-Force Protection")
    pdf.body_text(
        "Administrator passwords and Teacher 4-digit PINs are never stored in plaintext. DataBaseSystem uses "
        "PBKDF2-HMAC-SHA256 with 310,000 iterations (TEACHER_PIN_ITERATIONS = 310_000) and random per-record "
        "salts, verified via hmac.compare_digest(). Both /api/auth/login and authorize_registration() enforce "
        "rate limiting (5 consecutive failures trigger a 60-second HTTP 429 lockout)."
    )

    # =========================================================================
    # CHAPTER 8: DATA FLOW & INTER-PROCESS COMMUNICATION
    # =========================================================================
    pdf.chapter_title("8", "Data Flow & Inter-Process Communication")
    pdf.body_text(
        "Data flows across three primary channels:\n"
        "1. Camera -> API Server (Port 5000): On startup or reload_embeddings(), DeepFaceThread calls "
        "Network.get_embeddings() -> GET /api/students/embeddings with header X-ClassSync-Service. When a "
        "student is recognized, _send_attendance() calls POST /api/attendance. If port 5000 is unreachable, "
        "Camera falls back to its registered local_backend callbacks.\n"
        "2. Browser <-> Web App (Port 8000): The browser receives live video via multipart/x-mixed-replace "
        "MJPEG on /video_feed, polls /api/recognition/current and /api/attendance/live for real-time updates, "
        "and performs authenticated CRUD/analytics requests over JSON.\n"
        "3. Web App -> SQLite: All staff directory, manual attendance, analytics, and session validation queries "
        "execute through DataBaseSystem.connect() with foreign keys enabled."
    )

    # =========================================================================
    # CHAPTER 9: DATABASE & STORAGE ARCHITECTURE
    # =========================================================================
    pdf.chapter_title("9", "Database & Storage Architecture", orientation="P")
    pdf.add_figure(
        DIAGRAMS_DIR / "03_database_er_diagram.png",
        "Figure 9.1 — SQLite Database Schema & Entity-Relationship Diagram",
        "All 6 tables in resources/database/registration.db with primary keys, unique constraints, indexes, and foreign keys.",
        max_h=116.0,
    )
    pdf.body_text(
        "DataBaseSystem.init() creates 6 tables (students, attendance, teachers, teacher_attendance, "
        "administrators, app_meta) and two date indexes (idx_attendance_date, idx_teacher_attendance_date). "
        "It also performs automatic schema upgrades for legacy databases (renaming dob -> date_of_birth, "
        "adding embedding, optional_sub_2, teacher pin_salt/pin_hash, and assigned_class/assigned_section). "
        "In the inspected project database (resources/database/registration.db), there are currently 4 students, "
        "2 teachers, 1 administrator, 7 student attendance records, and 1 teacher attendance record."
    )

    # =========================================================================
    # CHAPTER 10: SECURITY, RBAC & API REFERENCE
    # =========================================================================
    pdf.chapter_title("10", "Security, RBAC & API Reference", orientation="P")
    pdf.add_figure(
        DIAGRAMS_DIR / "04_auth_and_enrollment_flow.png",
        "Figure 10.1 — Security, RBAC & Two-Step Face Enrollment Workflow",
        "Shows two-step enrollment (POST /api/scan -> POST /api/enroll), @role_required RBAC, and X-ClassSync-Service HMAC auth.",
        max_h=116.0,
    )

    pdf.chapter_title("10 (cont.)", "REST API Endpoint Reference", orientation="P")
    api_rows = [
        ["POST /api/registration", "server.py (5000)", "Admin/Teacher Auth", "Register student or teacher with 512-d embedding"],
        ["GET /api/students/embeddings", "server.py (5000)", "X-ClassSync-Service", "Return all enrolled student/teacher 512-d embeddings"],
        ["POST /api/attendance", "server.py (5000)", "X-ClassSync-Service", "Record automatic attendance from camera service"],
        ["GET /api/attendance/today", "server.py (5000)", "Blocked (401)", "Redirects callers to authenticated web session"],
        ["GET /video_feed", "frontend/app.py (8000)", "Public", "MJPEG live video stream with bounding boxes"],
        ["GET /api/recognition/current", "frontend/app.py (8000)", "Public", "Current recognized student or unknown-face status"],
        ["POST /api/scan", "frontend/app.py (8000)", "Public", "Capture face snapshot -> returns 600s TTL scan_id"],
        ["POST /api/enroll", "frontend/app.py (8000)", "Admin/Teacher Auth", "Commit pending scan_id + form data to database"],
        ["POST /api/auth/login", "frontend/app.py (8000)", "Public (Rate-limited)", "Sign in as Teacher (PIN) or Admin (Email+Password)"],
        ["GET /api/attendance/records", "frontend/app.py (8000)", "Teacher or Admin", "Fetch student attendance records for a date"],
        ["POST /api/attendance/status", "frontend/app.py (8000)", "Staff Auth / Session", "Manually mark student present or absent"],
        ["GET /api/teacher-attendance/records", "frontend/app.py (8000)", "Teacher or Admin", "Fetch teacher presence records for a date"],
        ["GET /api/directory/students", "frontend/app.py (8000)", "Teacher or Admin", "List students (class-scoped for teachers)"],
        ["GET /api/directory/teachers", "frontend/app.py (8000)", "Admin Only", "List all teachers and contact/PIN metadata"],
        ["GET /api/analytics/attendance", "frontend/app.py (8000)", "Teacher or Admin", "Aggregate attendance rates & historical trends"],
        ["GET/PUT /api/admin/account", "frontend/app.py (8000)", "Admin Only", "View or update main administrator profile"],
    ]
    pdf.add_table(["Endpoint", "Process", "Access Control", "Purpose"], api_rows, [48, 30, 32, 60])

    # =========================================================================
    # CHAPTER 11: SCREENSHOTS & SCREENSHOT-TO-SOURCE-CODE RELATIONSHIPS
    # =========================================================================
    pdf.chapter_title("11", "Application Screenshots & Screenshot-to-Code Relationships", orientation="P")
    pdf.body_text(
        "All 11 screenshots below were captured live from the running ClassSync application (app/server.py "
        "on port 5000 and app/main.py on port 8000) using headless Chrome DevTools Protocol against a "
        "temporary copy of registration.db. Each screenshot is paired directly with the exact original "
        "source code responsible for rendering and powering it."
    )

    def make_block(rel_path: str, start_pat: str, end_pat: str, desc: str, lang: str = "python"):
        code, s_ln, e_ln = slice_by_markers(rel_path, start_pat, end_pat)
        return (f"{rel_path} (lines {s_ln}-{e_ln}) — {desc}", code, s_ln, lang)

    screenshot_specs = [
        {
            "file": "01_home_landing.png",
            "title": "Screenshot 11.1 — Home Landing View (#homeView)",
            "caption": "Initial landing screen at http://127.0.0.1:8000 showing the ClassSync hexagon logo, orbital ring animation, and 'Tap logo to start' prompt.",
            "what": "Displays the hero landing view (#homeView) with the ClassSync hexagon logo (/assets/hexagon-logo.jpeg) centered inside an orbital ring and the 'Tap logo to start' trigger.",
            "files": "app/frontend/app.py (serve_asset, home) & app/frontend/templates/index.html (#homeView, showHome)",
            "blocks": [make_block("app/frontend/app.py", "@app.get(\"/assets/<filename>\")", "return render_template(\"index.html\")", "Asset & SPA Route Handler")],
            "how": "Flask serves the single-page index.html for '/' and all client routes, while serve_asset() restricts /assets/ to ALLOWED_ASSETS. In index.html, #homeView is visible by default on initial load.",
        },
        {
            "file": "03_camera_live_attendance.png",
            "title": "Screenshot 11.3 — Live Camera Attendance View (/camera)",
            "caption": "Real-time webcam MJPEG stream (/video_feed), recognition status indicator, and today's live student attendance table.",
            "what": "Streams live frames from OpenCV VideoCapture(0) with green/orange bounding boxes drawn by Camera.get_stream_frame(), while JS polls /api/recognition/current and /api/attendance/live.",
            "files": "app/frontend/app.py (/video_feed, /api/recognition/current) & app/vision/camera.py (get_stream_frame)",
            "blocks": [make_block("app/vision/camera.py", "def get_stream_frame(self):", "return buffer.tobytes() if encoded else None", "MJPEG Frame Annotation & Encoding")],
            "how": "get_stream_frame() copies the latest _frame and _faces under _lock, draws bounding boxes and labels ('Unknown Person' or student name), JPEG-encodes the frame, and yields it to /video_feed.",
        },
        {
            "file": "04_student_registration.png",
            "title": "Screenshot 11.4 — Student & Teacher Face Registration (/register)",
            "caption": "Two-step registration view showing Student/Teacher role tabs, student metadata form, live camera preview, and staff authorization step.",
            "what": "Allows switching between Student and Teacher registration forms. Step 1 captures a 512-d face embedding via POST /api/scan; Step 2 authorizes and saves via POST /api/enroll.",
            "files": "app/frontend/app.py (scan_person, enroll_person) & app/frontend/templates/index.html (openRegistrationView)",
            "blocks": [make_block("app/frontend/app.py", "@app.post(\"/api/scan\")", "Face capture succeeded. Continue to authorize and finish.", "Face Scan Capture Endpoint")],
            "how": "scan_person() calls camera.scan_face() to extract a 512-d vector, stores it in pending_scans with a 600s TTL UUID token, and returns scan_id for the subsequent /api/enroll submission.",
        },
        {
            "file": "05_staff_login_modal.png",
            "title": "Screenshot 11.5 — Staff Sign-In Modal (#authModal)",
            "caption": "Modal dialog supporting Teacher 4-digit PIN authentication and Administrator email/password sign-in.",
            "what": "Presents role selection (Teacher vs Administrator), dynamically toggling PIN vs Email/Password inputs, and submits credentials to POST /api/auth/login.",
            "files": "app/frontend/app.py (login) & app/frontend/templates/index.html (openAuthModal, authForm submit)",
            "blocks": [make_block("app/frontend/app.py", "@app.post(\"/api/auth/login\")", "return jsonify({\"success\": True, \"role\": role, \"user\": user})", "Rate-Limited Staff Login")],
            "how": "login() checks per-IP/role brute-force lockouts (5 failures -> 429), verifies credentials via DataBaseSystem, clears/populates the HttpOnly session cookie, and returns the user profile.",
        },
        {
            "file": "06_admin_dashboard_overview.png",
            "title": "Screenshot 11.6 — Administrator Dashboard Overview (/dashboard)",
            "caption": "Authenticated workspace overview displaying student/teacher totals, today's attendance summary KPIs, and distribution pie charts.",
            "what": "Renders organization-wide KPIs fetched from GET /api/overview and draws SVG/CSS pie distribution charts via renderPieDistribution().",
            "files": "app/frontend/app.py (overview) & app/frontend/templates/index.html (loadOverviewPage, renderPieDistribution)",
            "blocks": [make_block("app/frontend/app.py", "@app.get(\"/api/overview\")", "\"teacher_summary\": database.get_attendance_summary(\"teacher\", today)", "Overview KPI Aggregation")],
            "how": "overview() queries list_students(), list_teachers(), get_class_options(), and daily attendance summaries for both students and teachers, returning a single JSON payload to loadOverviewPage().",
        },
        {
            "file": "07_manual_student_attendance.png",
            "title": "Screenshot 11.7 — Manual Student Attendance (/manual-attendance)",
            "caption": "Date-selectable student attendance roster with Present/Absent manual override controls.",
            "what": "Displays all students for the selected date with current status badges and action buttons to mark Present or Absent via POST /api/attendance/status.",
            "files": "app/frontend/app.py (attendance_records, update_attendance) & index.html (fetchManualAttendance)",
            "blocks": [make_block("app/frontend/app.py", "@app.get(\"/api/attendance/records\")", "\"summary\": database.get_attendance_summary(\"student\", target_date)", "Student Attendance Records & Manual Update")],
            "how": "attendance_records() validates the ISO date and returns daily records; update_attendance() authorizes via session or inline credentials, updates SQLite, and caches the status in camera.",
        },
        {
            "file": "08_teacher_attendance.png",
            "title": "Screenshot 11.8 — Teacher Attendance (/teacher-attendance)",
            "caption": "Staff presence tracking table allowing authorized staff to mark teacher attendance for any date.",
            "what": "Lists enrolled teachers with their subject, assigned class/section, and daily presence status, backed by /api/teacher-attendance/records and /status.",
            "files": "app/frontend/app.py (teacher_attendance_records, update_teacher_attendance)",
            "blocks": [make_block("app/frontend/app.py", "@app.get(\"/api/teacher-attendance/records\")", "\"summary\": database.get_attendance_summary(\"teacher\", target_date)", "Teacher Attendance Endpoints")],
            "how": "Queries get_all_teacher_presence(attendance_date) and updates teacher_attendance rows via set_teacher_presence() with audit metadata (marked_by).",
        },
        {
            "file": "09_students_directory.png",
            "title": "Screenshot 11.9 — Students Directory (/students)",
            "caption": "Searchable and class-filterable student roster with Edit and Remove actions.",
            "what": "Displays enrolled students (filtered to the teacher's assigned class if signed in as a teacher, or all students for admin) with Edit and authorized Remove modals.",
            "files": "app/frontend/app.py (student_directory, edit_student, remove_student)",
            "blocks": [make_block("app/frontend/app.py", "@app.get(\"/api/directory/students\")", "return jsonify({\"success\": True, \"students\": students})", "Role-Scoped Student Directory")],
            "how": "Passes teacher_id=session['principal_id'] when role=='teacher' so teachers only see students in their assigned class/section, while admins see the full roster.",
        },
        {
            "file": "10_teachers_directory.png",
            "title": "Screenshot 11.10 — Teachers Directory (/teachers)",
            "caption": "Administrator-only teacher directory showing teacher IDs, subjects, assigned classes, contact details, and Edit/PIN Reset.",
            "what": "Restricted to role='admin'; lists all teachers and allows updating contact details, assigned class/section, and resetting 4-digit PINs.",
            "files": "app/frontend/app.py (teacher_directory, edit_teacher)",
            "blocks": [
                make_block("app/frontend/app.py", "@app.get(\"/api/directory/teachers\")", "return jsonify({\"success\": True, \"teachers\": teachers})", "Admin Teacher Directory"),
                make_block("app/frontend/app.py", "@app.put(\"/api/directory/teachers/<teacher_id>\")", "return jsonify({\"success\": True, \"message\": message})", "Admin Teacher Edit"),
            ],
            "how": "@role_required('admin') enforces admin-only access; edit_teacher() validates unique email/PIN conflicts (HTTP 409) and triggers camera.reload_embeddings().",
        },
        {
            "file": "11_attendance_analytics.png",
            "title": "Screenshot 11.11 — Attendance Analytics (/analytics)",
            "caption": "Historical attendance analytics view with Student/Teacher scope toggle and per-person attendance rate breakdown.",
            "what": "Fetches aggregate attendance statistics from GET /api/analytics/attendance and lets staff drill into individual student/teacher history modals.",
            "files": "app/frontend/app.py (attendance_analytics, student_analytics_history)",
            "blocks": [make_block("app/frontend/app.py", "@app.get(\"/api/analytics/attendance\")", "return jsonify({\"success\": True, \"student\": student, \"history\": history})", "Attendance Analytics Endpoints")],
            "how": "Validates scope ('student' or 'teacher'), queries database.get_attendance_analytics(scope), and returns summary metrics and per-person attendance history.",
        },
        {
            "file": "12_admin_settings.png",
            "title": "Screenshot 11.12 — Administrator Settings (/settings)",
            "caption": "Administrator account management form for updating name, email, phone, and password.",
            "what": "Loads the signed-in administrator's profile from GET /api/admin/account and submits updates to PUT /api/admin/account.",
            "files": "app/frontend/app.py (admin_account, update_admin_account)",
            "blocks": [make_block("app/frontend/app.py", "@app.get(\"/api/admin/account\")", "return jsonify({\"success\": True, \"message\": message, \"admin\": profile})", "Admin Account Profile Endpoints")],
            "how": "Verifies @role_required('admin'), updates the administrators table via database.update_admin(), and refreshes session['display_name'].",
        },
    ]

    for spec in screenshot_specs:
        pdf.section_heading(spec["title"])
        pdf.add_figure(SCREENSHOTS_DIR / spec["file"], spec["title"], spec["caption"], max_h=102.0)
        pdf.body_text(f"What is happening: {spec['what']}\nResponsible source files: {spec['files']}")
        for blk_label, blk_code, blk_start, blk_lang in spec["blocks"]:
            pdf.add_code_block(blk_label, blk_code, start_line=blk_start, lang=blk_lang)
        pdf.body_text(f"How the code produces this result: {spec['how']}")

    # =========================================================================
    # CHAPTER 12: AUTOMATED TESTING & VERIFICATION RESULTS
    # =========================================================================
    pdf.chapter_title("12", "Automated Testing & Verification Results", orientation="P")
    pdf.body_text(
        "The repository includes an automated unittest suite in tests/test_classsync_access.py containing "
        "9 test cases across InitialSetupTests, TeacherAttendanceWorkflowTests, and ApiServiceTests. "
        "Running .\\.venv\\Scripts\\python.exe -m unittest discover -s tests -v produced the following "
        "actual observed results (8 passed, 1 failed):"
    )
    test_rows = [
        ["test_first_admin_setup_runs_once_and_hashes_password", "PASS", "Verifies one-time admin creation and password hashing"],
        ["test_camera_api_is_service_authenticated_and_automatic_attendance_still_works", "PASS", "Verifies X-ClassSync-Service token on port 5000 API"],
        ["test_attendance_and_roster_apis_require_teacher_session", "FAIL", "Test asserts admin gets 403 on /api/attendance/records, but app.py allows ('teacher', 'admin') -> 200"],
        ["test_camera_identification_reports_students_and_unknown_faces", "PASS", "Verifies Camera.get_current_identification() known/unknown states"],
        ["test_recognition_api_returns_database_identity_and_unknown_status", "PASS", "Verifies /api/recognition/current JSON output"],
        ["test_student_removal_requires_authorization_and_cleans_attendance_and_embedding", "PASS", "Verifies authorized DELETE and cascading cleanup"],
        ["test_student_roll_numbers_remain_unique", "PASS", "Verifies HTTP 409 on duplicate roll_number"],
        ["test_teacher_directory_keeps_contact_details_and_allows_pin_reset", "PASS", "Verifies teacher update & PIN reset"],
        ["test_teacher_registration_saves_contact_details_and_requires_admin_authorization", "PASS", "Verifies admin-only teacher registration"],
    ]
    pdf.add_table(["Test Case", "Result", "Verified Behavior"], test_rows, [85, 16, 69])

    # =========================================================================
    # CHAPTER 13: COMPLETE ORIGINAL SOURCE CODE APPENDIX
    # =========================================================================
    pdf.chapter_title("13", "Complete Original Source Code Appendix", orientation="P")
    pdf.body_text(
        "This appendix contains the complete, verbatim, untruncated original source code for every active "
        "Python module, frontend template, automated test file, and build/configuration file in the project. "
        "Landscape orientation is used to preserve readability of long lines and wide HTML/JS/Python blocks."
    )

    appendix_files = [
        ("app/main.py", "python"),
        ("app/server.py", "python"),
        ("app/core/constants.py", "python"),
        ("app/core/metadata.py", "python"),
        ("app/core/paths.py", "python"),
        ("app/core/setup.py", "python"),
        ("app/database/database.py", "python"),
        ("app/database/mockdb.py", "python"),
        ("app/vision/recogination.py", "python"),
        ("app/vision/network.py", "python"),
        ("app/vision/camera.py", "python"),
        ("app/frontend/app.py", "python"),
        ("app/frontend/templates/index.html", "html"),
        ("tests/test_classsync_access.py", "python"),
        ("requirements.txt", "text"),
        ("app.spec", "python"),
        ("server.spec", "python"),
        ("compile.bat", "bat"),
        ("setup.bat", "bat"),
        ("activate.bat", "bat"),
        (".gitignore", "text"),
        (".vscode/settings.json", "text"),
    ]

    for rel_path, lang in appendix_files:
        p = ROOT / rel_path
        content = p.read_text(encoding="utf-8", errors="replace")
        line_count = len(content.splitlines())
        pdf.section_heading(f"{rel_path} ({line_count} lines, {p.stat().st_size} bytes)")
        pdf.add_code_block(f"File: {rel_path}", content, start_line=1, lang=lang)

    # =========================================================================
    # CHAPTER 14: CONCLUSION
    # =========================================================================
    pdf.chapter_title("14", "Conclusion", orientation="P")
    pdf.body_text(
        "ClassSync (v0.5.0) demonstrates a complete, end-to-end AI attendance platform combining real-time "
        "OpenCV + DeepFace (Facenet512) facial recognition with a role-based Flask web application, a "
        "service-authenticated REST API server, and a schema-migrated SQLite persistence layer. All "
        "core workflows—initial administrator setup, two-step face enrollment, live MJPEG recognition, "
        "idempotent daily attendance, manual overrides, class-scoped teacher access, analytics, and "
        "PyInstaller packaging—are implemented in the inspected source code and verified against live "
        "execution."
    )

    OUT_PDF.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(OUT_PDF))
    print(f"Successfully generated {OUT_PDF} ({OUT_PDF.stat().st_size:,} bytes, {pdf.page_no()} pages)")


if __name__ == "__main__":
    main()
