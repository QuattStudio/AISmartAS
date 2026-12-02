from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "Project_Documentation" / "Diagrams"

FONT_REG = r"C:\Windows\Fonts\segoeui.ttf"
FONT_BOLD = r"C:\Windows\Fonts\segoeuib.ttf"
FONT_MONO = r"C:\Windows\Fonts\consola.ttf"

# Palette
BG = (248, 250, 252)
WHITE = (255, 255, 255)
NAVY = (15, 23, 42)
SLATE = (71, 85, 105)
MUTED = (100, 116, 139)
BORDER = (203, 213, 225)
BLUE = (37, 99, 235)
BLUE_BG = (239, 246, 255)
TEAL = (13, 148, 136)
TEAL_BG = (240, 253, 250)
AMBER = (217, 119, 6)
AMBER_BG = (255, 251, 235)
PURPLE = (124, 58, 237)
PURPLE_BG = (245, 243, 255)
RED = (220, 38, 38)
RED_BG = (254, 242, 242)
GREEN = (22, 163, 74)
GREEN_BG = (240, 253, 244)


def fnt(path, size):
    return ImageFont.truetype(path, size)


def draw_round_box(draw, xy, fill, outline, radius=16, width=3):
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)


def draw_arrow(draw, p1, p2, color=SLATE, width=4, head=14):
    draw.line([p1, p2], fill=color, width=width)
    import math
    angle = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
    a1 = angle + math.pi * 0.82
    a2 = angle - math.pi * 0.82
    h1 = (p2[0] + head * math.cos(a1), p2[1] + head * math.sin(a1))
    h2 = (p2[0] + head * math.cos(a2), p2[1] + head * math.sin(a2))
    draw.polygon([p2, h1, h2], fill=color)


def draw_text_block(draw, x, y, lines, font, fill=NAVY, line_gap=8):
    cy = y
    for line in lines:
        draw.text((x, cy), line, font=font, fill=fill)
        bbox = draw.textbbox((x, cy), line, font=font)
        cy = bbox[3] + line_gap
    return cy


def make_system_architecture():
    W, H = 2200, 1400
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    # Title
    d.text((60, 40), "ClassSync — Overall System Architecture", font=fnt(FONT_BOLD, 44), fill=NAVY)
    d.text((60, 96), "Two-process Flask + OpenCV + DeepFace + SQLite architecture (app/main.py & app/server.py)", font=fnt(FONT_REG, 24), fill=SLATE)

    # Browser Client Box
    draw_round_box(d, (60, 160, 2140, 310), WHITE, BLUE, width=4)
    d.text((90, 180), "Web Browser Client (http://127.0.0.1:8000)", font=fnt(FONT_BOLD, 28), fill=BLUE)
    d.text((90, 222), "Single-Page Application (app/frontend/templates/index.html): Home, Live Camera Feed (/video_feed), Registration, Dashboard,", font=fnt(FONT_REG, 22), fill=NAVY)
    d.text((90, 256), "Manual Student & Teacher Attendance, Student/Teacher Directories, Analytics & Settings. Polls /api/recognition/current & /api/attendance/live.", font=fnt(FONT_REG, 22), fill=NAVY)

    # Process 1: app/main.py
    draw_round_box(d, (60, 370, 1280, 1140), BLUE_BG, BLUE, width=4)
    d.text((90, 392), "Process 1: Camera & Web Application (app/main.py — Port 8000)", font=fnt(FONT_BOLD, 28), fill=BLUE)

    # Frontend Flask App
    draw_round_box(d, (95, 455, 655, 765), WHITE, BORDER, width=3)
    d.text((120, 475), "Flask Web App (app/frontend/app.py)", font=fnt(FONT_BOLD, 24), fill=NAVY)
    draw_text_block(d, 120, 518, [
        "• Session Auth & RBAC (@role_required)",
        "• Rate-limited Login (5 fails -> 60s lock)",
        "• MJPEG Stream (/video_feed)",
        "• Face Scan Buffer (pending_scans, 600s TTL)",
        "• Attendance, Directory & Analytics APIs",
        "• Local backend callbacks for Camera",
    ], fnt(FONT_REG, 20), SLATE)

    # Vision Subsystem
    draw_round_box(d, (690, 455, 1245, 765), WHITE, TEAL, width=3)
    d.text((715, 475), "Vision Subsystem (app/vision/)", font=fnt(FONT_BOLD, 24), fill=TEAL)
    draw_text_block(d, 715, 518, [
        "• camera.py: CameraCaptureThread (640x480)",
        "• camera.py: DeepFaceThread (0.5x scale)",
        "• recogination.py: DeepFace Facenet512",
        "• OpenCV face detector + cosine_distance",
        "• Threshold < 0.30 -> Match & Queue Attendance",
        "• network.py: HTTP client to Port 5000",
    ], fnt(FONT_REG, 20), SLATE)

    # Core Subsystem
    draw_round_box(d, (95, 800, 655, 1105), WHITE, PURPLE, width=3)
    d.text((120, 820), "Core Infrastructure (app/core/)", font=fnt(FONT_BOLD, 24), fill=PURPLE)
    draw_text_block(d, 120, 862, [
        "• setup.py: Interactive 1st-run Admin setup",
        "• logging (stdlib): Timestamped file & console logs",
        "• paths.py: PyInstaller & source path resolver",
        "• metadata.py: App name (ClassSync) & v0.5.0",
        "• constants.py: ExitStatus (SUCCESS / FAILURE)",
    ], fnt(FONT_REG, 20), SLATE)

    # Local Fallback
    draw_round_box(d, (690, 800, 1245, 1105), WHITE, AMBER, width=3)
    d.text((715, 820), "In-Process Fallback & Hardware", font=fnt(FONT_BOLD, 24), fill=AMBER)
    draw_text_block(d, 715, 862, [
        "• OpenCV VideoCapture(0) Hardware Webcam",
        "• Direct SQLite fallback when Port 5000",
        "  API server is unavailable:",
        "  embeddings_loader & attendance_handler",
        "• Daily attendance_recorded memory cache",
    ], fnt(FONT_REG, 20), SLATE)

    # Process 2: app/server.py
    draw_round_box(d, (1360, 370, 2140, 1140), TEAL_BG, TEAL, width=4)
    d.text((1390, 392), "Process 2: API Server (app/server.py — Port 5000)", font=fnt(FONT_BOLD, 28), fill=TEAL)

    draw_round_box(d, (1395, 455, 2105, 765), WHITE, BORDER, width=3)
    d.text((1420, 475), "ServerSystem Flask API", font=fnt(FONT_BOLD, 24), fill=NAVY)
    draw_text_block(d, 1420, 518, [
        "• before_request: HMAC X-ClassSync-Service check",
        "• POST /api/registration (Admin/Teacher auth)",
        "• GET  /api/students/embeddings (512-d vectors)",
        "• POST /api/attendance (Service-authenticated)",
        "• GET  /api/attendance/today (401 web-session guard)",
    ], fnt(FONT_REG, 20), SLATE)

    draw_round_box(d, (1395, 800, 2105, 1105), WHITE, GREEN, width=3)
    d.text((1420, 820), "DataBaseSystem (app/database/database.py)", font=fnt(FONT_BOLD, 24), fill=GREEN)
    draw_text_block(d, 1420, 862, [
        "• Thread-safe SQLite context manager (FK ON)",
        "• Salted PBKDF2-HMAC-SHA256 / scrypt hashing",
        "• Registration & removal authorization + lockout",
        "• Student & Teacher CRUD + Attendance analytics",
        "• Service token stored in app_meta table",
    ], fnt(FONT_REG, 20), SLATE)

    # Storage & Logs row
    draw_round_box(d, (60, 1195, 1280, 1340), WHITE, SLATE, width=3)
    d.text((90, 1215), "Application Logs (resources/logs/app_*.log & api_*.log)", font=fnt(FONT_BOLD, 24), fill=NAVY)
    d.text((90, 1255), "Privacy-filtered logs: records startup, HTTP status/timing, auth outcomes, and camera state — never PII, PINs, or embeddings.", font=fnt(FONT_REG, 20), fill=SLATE)

    draw_round_box(d, (1360, 1195, 2140, 1340), AMBER_BG, AMBER, width=4)
    d.text((1390, 1215), "SQLite Database (resources/database/registration.db)", font=fnt(FONT_BOLD, 24), fill=AMBER)
    d.text((1390, 1255), "Tables: students, attendance, teachers, teacher_attendance, administrators, app_meta", font=fnt(FONT_REG, 20), fill=NAVY)

    # Arrows
    draw_arrow(d, (375, 310), (375, 455), BLUE, width=5)
    draw_arrow(d, (1245, 600), (1395, 600), TEAL, width=5)
    d.text((1252, 565), "HTTP + Token", font=fnt(FONT_BOLD, 18), fill=TEAL)
    draw_arrow(d, (1750, 1105), (1750, 1195), AMBER, width=5)
    draw_arrow(d, (375, 1105), (375, 1195), SLATE, width=5)

    img.save(OUT_DIR / "01_system_architecture.png")


def make_execution_flow():
    W, H = 2200, 1300
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    d.text((60, 40), "Startup, Multi-Threading & Real-Time Recognition Pipeline", font=fnt(FONT_BOLD, 42), fill=NAVY)
    d.text((60, 94), "Execution flow across app/main.py, CameraCaptureThread, DeepFaceThread, and Web UI", font=fnt(FONT_REG, 24), fill=SLATE)

    # Top row: Startup sequence
    steps = [
        ("1. Logger Init", "logger.initialize()\napp.log + metadata", BLUE),
        ("2. Admin Setup", "run_initial_admin_setup()\nCheck administrators table", PURPLE),
        ("3. Camera Open", "cv2.VideoCapture(0)\n640x480, buffer=1", TEAL),
        ("4. Worker Threads", "Start Capture & AI\ndaemon threads", GREEN),
        ("5. Flask Server", "web_app.run()\n127.0.0.1:8000", AMBER),
    ]
    sx = 60
    for idx, (title, desc, col) in enumerate(steps):
        draw_round_box(d, (sx, 165, sx + 380, 315), WHITE, col, width=4)
        d.text((sx + 24, 185), title, font=fnt(FONT_BOLD, 24), fill=col)
        d.text((sx + 24, 228), desc, font=fnt(FONT_REG, 20), fill=NAVY)
        if idx < len(steps) - 1:
            draw_arrow(d, (sx + 380, 240), (sx + 425, 240), SLATE, width=4)
        sx += 425

    # Thread 1: CameraCaptureThread
    draw_round_box(d, (60, 380, 680, 820), BLUE_BG, BLUE, width=4)
    d.text((90, 402), "Thread A: CameraCaptureThread", font=fnt(FONT_BOLD, 26), fill=BLUE)
    draw_text_block(d, 90, 455, [
        "1. Check _running and _enrolling flags",
        "2. If _enrolling: sleep 20ms (pause capture)",
        "3. cam.read() -> raw BGR frame (640x480)",
        "4. Acquire self._lock -> store self._frame",
        "5. Repeat continuously while _running",
    ], fnt(FONT_REG, 21), NAVY, line_gap=14)
    draw_round_box(d, (90, 695, 650, 790), WHITE, BLUE, width=2)
    d.text((110, 712), "Shared State (protected by self._lock):", font=fnt(FONT_BOLD, 20), fill=BLUE)
    d.text((110, 745), "self._frame (latest BGR)  |  self._faces (boxes)", font=fnt(FONT_MONO, 19), fill=NAVY)

    # Thread 2: DeepFaceThread
    draw_round_box(d, (740, 380, 1540, 1230), TEAL_BG, TEAL, width=4)
    d.text((770, 402), "Thread B: DeepFaceThread (_ai_loop)", font=fnt(FONT_BOLD, 26), fill=TEAL)
    draw_text_block(d, 770, 455, [
        "1. Load / Reload 512-d embeddings:",
        "   GET /api/students/embeddings (fallback: local DB)",
        "2. Copy self._frame & downscale by aiScale=0.5 (320x240)",
        "3. Acquire _recognition_lock -> DeepFace.represent()",
        "   Model: Facenet512 | Detector: opencv | align=True",
        "4. Filter detections: face_confidence > 0.5, w,h > 20",
        "5. Scale boxes back (x2) & run _match_face():",
        "   Compute cosine_distance() vs all known embeddings",
        "   If min_dist < 0.30 -> Known Student; else Unknown",
        "6. Update self._faces under self._lock",
        "7. If student matched -> _schedule_attendance():",
        "   Check _attendance_recorded & _attendance_pending",
        "   Enforce 5s retry cooldown -> spawn daemon thread",
        "   POST /api/attendance (fallback: local DB)",
    ], fnt(FONT_REG, 21), NAVY, line_gap=11)

    # Consumers
    draw_round_box(d, (1600, 380, 2140, 780), AMBER_BG, AMBER, width=4)
    d.text((1630, 402), "Web Stream & UI Consumers", font=fnt(FONT_BOLD, 26), fill=AMBER)
    draw_text_block(d, 1630, 455, [
        "• GET /video_feed (MJPEG):",
        "  camera.get_stream_frame()",
        "  Draws green/orange boxes &",
        "  JPEG-encodes every 50ms",
        "",
        "• GET /api/recognition/current:",
        "  Returns largest known student",
        "  or 'Unknown Person' status",
    ], fnt(FONT_REG, 21), NAVY, line_gap=10)

    draw_round_box(d, (1600, 830, 2140, 1230), PURPLE_BG, PURPLE, width=4)
    d.text((1630, 852), "Two-Step Registration Scan", font=fnt(FONT_BOLD, 26), fill=PURPLE)
    draw_text_block(d, 1630, 905, [
        "1. POST /api/scan -> scan_face()",
        "   Sets _enrolling=True, snapshots",
        "   _frame, extracts 512-d vector",
        "   Stores in pending_scans[uuid]",
        "2. POST /api/enroll:",
        "   Verifies staff auth, saves to DB,",
        "   calls camera.reload_embeddings()",
    ], fnt(FONT_REG, 21), NAVY, line_gap=10)

    draw_arrow(d, (680, 560), (740, 560), BLUE, width=5)
    draw_arrow(d, (1540, 560), (1600, 560), AMBER, width=5)
    draw_arrow(d, (680, 750), (1600, 980), PURPLE, width=4)

    img.save(OUT_DIR / "02_execution_and_threading_flow.png")


def make_db_er_diagram():
    W, H = 2200, 1350
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    d.text((60, 40), "SQLite Database Schema & Entity Relationships", font=fnt(FONT_BOLD, 42), fill=NAVY)
    d.text((60, 94), "Defined in app/database/database.py (DataBaseSystem.init) — resources/database/registration.db", font=fnt(FONT_REG, 24), fill=SLATE)

    def draw_table(x, y, w, title, cols, color):
        row_h = 34
        h = 58 + len(cols) * row_h + 16
        draw_round_box(d, (x, y, x + w, y + h), WHITE, color, width=4)
        d.rounded_rectangle((x, y, x + w, y + 52), radius=14, fill=color)
        d.rectangle((x, y + 36, x + w, y + 52), fill=color)
        d.text((x + 18, y + 10), title, font=fnt(FONT_BOLD, 24), fill=WHITE)
        cy = y + 64
        for col_name, col_type in cols:
            d.text((x + 18, cy), col_name, font=fnt(FONT_MONO, 19), fill=NAVY)
            d.text((x + w - 210, cy), col_type, font=fnt(FONT_REG, 18), fill=MUTED)
            cy += row_h
        return (x, y, x + w, y + h)

    s_box = draw_table(60, 170, 620, "students", [
        ("id", "INTEGER PK"),
        ("name, father_name, mother_name", "TEXT NOT NULL"),
        ("date_of_birth", "TEXT NOT NULL"),
        ("roll_number", "TEXT UNIQUE"),
        ("class, section, stream", "TEXT NOT NULL"),
        ("optional_sub, optional_sub_2", "TEXT DEFAULT ''"),
        ("language_lit", "TEXT DEFAULT ''"),
        ("embedding", "TEXT (JSON 512-d)"),
        ("password_salt, password_hash", "TEXT"),
    ], BLUE)

    a_box = draw_table(780, 170, 620, "attendance", [
        ("id", "INTEGER PK"),
        ("student_id", "INTEGER FK -> students.id"),
        ("attendance_date", "TEXT (YYYY-MM-DD)"),
        ("timestamp", "TEXT (ISO-8601)"),
        ("status", "TEXT ('present'/'absent')"),
        ("UNIQUE(student_id, attendance_date)", "INDEX idx_attendance_date"),
    ], GREEN)

    t_box = draw_table(60, 660, 620, "teachers", [
        ("id", "INTEGER PK"),
        ("teacher_id", "TEXT UNIQUE"),
        ("name, subject", "TEXT"),
        ("phone, email", "TEXT"),
        ("assigned_class, assigned_section", "TEXT"),
        ("password_salt, password_hash", "TEXT"),
        ("pin_salt, pin_hash", "TEXT (PBKDF2 310k)"),
        ("embedding", "TEXT (JSON 512-d)"),
    ], TEAL)

    ta_box = draw_table(780, 660, 620, "teacher_attendance", [
        ("id", "INTEGER PK"),
        ("teacher_id", "INTEGER FK -> teachers.id"),
        ("attendance_date", "TEXT (YYYY-MM-DD)"),
        ("timestamp", "TEXT (ISO-8601)"),
        ("status", "TEXT DEFAULT 'present'"),
        ("source", "TEXT DEFAULT 'manual'"),
        ("marked_by", "TEXT DEFAULT ''"),
        ("UNIQUE(teacher_id, attendance_date)", "INDEX idx_teacher_att"),
    ], PURPLE)

    adm_box = draw_table(1490, 170, 640, "administrators", [
        ("id", "INTEGER PK"),
        ("name", "TEXT NOT NULL"),
        ("email", "TEXT UNIQUE NOCASE"),
        ("phone", "TEXT NOT NULL"),
        ("password_salt", "TEXT NOT NULL"),
        ("password_hash", "TEXT NOT NULL"),
        ("created_at", "TEXT NOT NULL"),
    ], RED)

    meta_box = draw_table(1490, 660, 640, "app_meta", [
        ("key", "TEXT PRIMARY KEY"),
        ("value", "TEXT NOT NULL"),
        ("-- Stores:", "service_token (32-byte hex)"),
        ("-- Stores:", "setup metadata flags"),
    ], AMBER)

    # FK arrows
    draw_arrow(d, (680, 260), (780, 260), GREEN, width=5)
    d.text((692, 225), "1 : N", font=fnt(FONT_BOLD, 20), fill=GREEN)

    draw_arrow(d, (680, 750), (780, 750), PURPLE, width=5)
    d.text((692, 715), "1 : N", font=fnt(FONT_BOLD, 20), fill=PURPLE)

    img.save(OUT_DIR / "03_database_er_diagram.png")


def make_auth_and_enrollment_flow():
    W, H = 2200, 1250
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    d.text((60, 40), "Security, RBAC & Two-Step Face Enrollment Workflow", font=fnt(FONT_BOLD, 42), fill=NAVY)
    d.text((60, 94), "Authorization controls across app/frontend/app.py, app/server.py, and app/database/database.py", font=fnt(FONT_REG, 24), fill=SLATE)

    # Left: Two-Step Enrollment
    draw_round_box(d, (60, 170, 1060, 1180), WHITE, BLUE, width=4)
    d.text((90, 195), "Two-Step Face Enrollment (Student & Teacher)", font=fnt(FONT_BOLD, 28), fill=BLUE)

    enroll_steps = [
        ("Step 1: Face Capture (POST /api/scan)", [
            "• User clicks 'Capture Face' on /register",
            "• camera.scan_face() pauses capture, extracts 512-d vector",
            "• Stored in memory: pending_scans[uuid] = (timestamp, vec)",
            "• TTL: 600 seconds; returns scan_id to browser",
        ], BLUE_BG, BLUE),
        ("Step 2: Staff Authorization (POST /api/enroll)", [
            "• Student enrollment: Teacher PIN (matching class/section) or Admin",
            "• Teacher enrollment: Main Administrator email + password required",
            "• Rate limit: _registration_auth_failures (5 fails -> 60s lockout)",
        ], AMBER_BG, AMBER),
        ("Step 3: Persistence & Live Reload", [
            "• database.add_student(data) or database.add_teacher(data)",
            "• Hashes Teacher PIN (PBKDF2-HMAC-SHA256, 310,000 iterations)",
            "• Pops scan_id from pending_scans; calls camera.reload_embeddings()",
            "• DeepFaceThread reloads embeddings on next loop iteration",
        ], GREEN_BG, GREEN),
    ]
    cy = 265
    for idx, (st_title, st_lines, bg, col) in enumerate(enroll_steps):
        draw_round_box(d, (95, cy, 1025, cy + 250), bg, col, width=3)
        d.text((120, cy + 18), st_title, font=fnt(FONT_BOLD, 23), fill=col)
        draw_text_block(d, 120, cy + 62, st_lines, fnt(FONT_REG, 20), NAVY, line_gap=10)
        if idx < len(enroll_steps) - 1:
            draw_arrow(d, (560, cy + 250), (560, cy + 295), SLATE, width=4)
        cy += 295

    # Right: RBAC & API Auth
    draw_round_box(d, (1120, 170, 2140, 1180), WHITE, PURPLE, width=4)
    d.text((1150, 195), "Session RBAC & Inter-Process Service Auth", font=fnt(FONT_BOLD, 28), fill=PURPLE)

    rbac_blocks = [
        ("Web Session Authentication (/api/auth/login)", [
            "• Admin: Email + Password verified against administrators table",
            "• Teacher: 4-digit PIN verified against teachers table",
            "• HttpOnly, SameSite=Lax cookie ('classsync_session')",
            "• Brute-force guard: 5 failed attempts -> HTTP 429 (60s)",
        ], PURPLE_BG, PURPLE),
        ("Role-Based Access Control (@role_required)", [
            "• Public: /, /camera, /video_feed, /api/overview, /api/attendance/live",
            "• Teacher + Admin: /api/directory/students, /api/attendance/records,",
            "  /api/teacher-attendance/records, /api/analytics/*",
            "• Admin Only: /api/directory/teachers, /api/admin/account",
        ], TEAL_BG, TEAL),
        ("API Server Service Token (app/server.py)", [
            "• /api/attendance & /api/students/embeddings require header:",
            "  X-ClassSync-Service: <32-byte hex token from app_meta>",
            "• Verified via constant-time hmac.compare_digest()",
            "• Unauthorized calls rejected with HTTP 401 & logged",
        ], RED_BG, RED),
    ]
    cy = 265
    for idx, (st_title, st_lines, bg, col) in enumerate(rbac_blocks):
        draw_round_box(d, (1155, cy, 2105, cy + 250), bg, col, width=3)
        d.text((1180, cy + 18), st_title, font=fnt(FONT_BOLD, 23), fill=col)
        draw_text_block(d, 1180, cy + 62, st_lines, fnt(FONT_REG, 20), NAVY, line_gap=10)
        cy += 295

    img.save(OUT_DIR / "04_auth_and_enrollment_flow.png")


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    make_system_architecture()
    make_execution_flow()
    make_db_er_diagram()
    make_auth_and_enrollment_flow()
    print("Generated 4 diagrams in", OUT_DIR)


if __name__ == "__main__":
    main()
