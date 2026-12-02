import logging
import os
import secrets
import threading
import time
import uuid
from datetime import date, datetime
from functools import wraps

from flask import Flask, Response, abort, g, jsonify, render_template, request, send_from_directory, session

from database.database import DataBaseSystem
from core.paths import project_path

logger = logging.getLogger(__name__)


app = Flask(__name__)
app.secret_key = os.environ.get("AISSMARTAS_SESSION_SECRET") or secrets.token_hex(32)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_NAME="classsync_session",
)
database = DataBaseSystem()
database.init()
from vision.camera import camera

camera.set_local_backend(
    embeddings_loader=lambda: database.get_embeddings(),
    attendance_handler=lambda person_type, person_id: database.mark_attendance(
        person_id, person_type
    ),
)

ALLOWED_ASSETS = {"class-sync-logo.jpeg", "hexagon-logo.jpeg"}

pending_scans = {}
pending_scans_lock = threading.Lock()
login_failures = {}
login_failures_lock = threading.Lock()


def role_required(*roles):
    def decorate(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            role = session.get("role")
            principal_id = session.get("principal_id")
            if not role or not principal_id:
                route = request.url_rule.rule if request.url_rule else request.endpoint
                logger.warning(f"Unauthorized request blocked: {request.method} {route}")
                return jsonify({"success": False, "message": "Sign in to continue"}), 401
            if role not in roles:
                route = request.url_rule.rule if request.url_rule else request.endpoint
                logger.warning(f"Role access denied: role={role} route={route}")
                return jsonify({"success": False, "message": "Your account does not have permission for this action"}), 403
            if database.get_user_profile(role, principal_id) is None:
                session.clear()
                route = request.url_rule.rule if request.url_rule else request.endpoint
                logger.warning(f"Expired session blocked: {request.method} {route}")
                return jsonify({"success": False, "message": "Your session is no longer valid"}), 401
            return view(*args, **kwargs)
        return wrapped
    return decorate


@app.before_request
def begin_request_log():
    g.request_started = time.perf_counter()


@app.after_request
def finish_request_log(response):
    if request.path not in {
        "/video_feed", "/api/recognition/current", "/api/attendance/live",
        "/api/auth/session", "/api/setup/status"
    }:
        elapsed_ms = (time.perf_counter() - getattr(g, "request_started", time.perf_counter())) * 1000
        if response.status_code >= 400 or request.path.startswith((
            "/api/auth/", "/api/enroll", "/api/directory/", "/api/attendance",
            "/api/teacher-attendance", "/api/analytics"
        )):
            route = request.url_rule.rule if request.url_rule else request.endpoint
            logger.info(f"HTTP {request.method} {route} status={response.status_code} elapsed_ms={elapsed_ms:.1f}")
    return response


@app.get("/assets/<filename>")
def serve_asset(filename):
    if filename not in ALLOWED_ASSETS:
        abort(404)
    return send_from_directory(project_path("resources", "assets"), filename)


@app.get("/")
@app.get("/camera")
@app.get("/attendance")
@app.get("/dashboard")
@app.get("/manual-attendance")
@app.get("/teacher-attendance")
@app.get("/students")
@app.get("/teachers")
@app.get("/analytics")
@app.get("/register")
@app.get("/settings")
def home():
    return render_template("index.html")


@app.get("/video_feed")
def video_feed():
    def frames():
        while True:
            frame = camera.get_stream_frame()
            if frame is not None:
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + frame + b"\r\n"
            time.sleep(0.05)

    return Response(frames(), mimetype="multipart/x-mixed-replace; boundary=frame")


@app.get("/api/setup/status")
def setup_status():
    return jsonify({"success": True, **database.setup_status()})


@app.post("/api/auth/login")
def login():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"success": False, "message": "Enter your sign-in details"}), 400
    role = data.get("role")
    identifier = data.get("identifier", "")
    password = data.get("password", "")
    pin = data.get("pin", "")
    if role == "admin":
        user = database.authenticate_admin(identifier, password)
    elif role == "teacher":
        user = database.authenticate_teacher(pin)
    else:
        return jsonify({"success": False, "message": "Only staff accounts can sign in"}), 400

    attempt_key = f"{request.remote_addr or 'local'}:{role}"
    now = time.monotonic()
    with login_failures_lock:
        attempts, blocked_until = login_failures.get(attempt_key, (0, 0))
        if blocked_until > now:
            return jsonify({"success": False, "message": "Too many attempts. Try again in a minute."}), 429
        if blocked_until:
            attempts, blocked_until = 0, 0
            login_failures[attempt_key] = (0, 0)
    if user is None:
        with login_failures_lock:
            attempts, blocked_until = login_failures.get(attempt_key, (0, 0))
            attempts = attempts + 1 if blocked_until <= now else attempts
            login_failures[attempt_key] = (attempts, now + 60 if attempts >= 5 else 0)
        logger.warning(f"Staff sign-in failed: role={role}")
        return jsonify({"success": False, "message": "Account or password is incorrect"}), 401

    with login_failures_lock:
        login_failures.pop(attempt_key, None)
    session.clear()
    session["role"] = role
    session["principal_id"] = user["id"]
    session["display_name"] = user["name"]
    logger.info(f"Staff sign-in succeeded: role={role}")
    return jsonify({"success": True, "role": role, "user": user})


@app.get("/api/auth/session")
def auth_session():
    role = session.get("role")
    principal_id = session.get("principal_id")
    if not role or not principal_id:
        return jsonify({"success": True, "authenticated": False})
    user = database.get_user_profile(role, principal_id)
    if user is None:
        session.clear()
        return jsonify({"success": True, "authenticated": False})
    return jsonify({"success": True, "authenticated": True, "role": role, "user": user})


@app.post("/api/auth/logout")
def logout():
    role = session.get("role", "unknown")
    session.clear()
    logger.info(f"Staff sign-out: role={role}")
    return jsonify({"success": True})


@app.get("/api/overview")
def overview():
    today = datetime.now().astimezone().date().isoformat()
    students = database.list_students()
    teachers = database.list_teachers()
    return jsonify({
        "success": students is not None and teachers is not None,
        "students": len(students or []),
        "teachers": len(teachers or []),
        "classes": database.get_class_options() or [],
        "student_summary": database.get_attendance_summary("student", today),
        "teacher_summary": database.get_attendance_summary("teacher", today),
    })


@app.get("/api/directory/students")
@role_required("admin", "teacher")
def student_directory():
    teacher_id = session["principal_id"] if session["role"] == "teacher" else None
    students = database.list_students(teacher_id=teacher_id)
    if students is None:
        return jsonify({"success": False, "message": "Could not load students"}), 500
    return jsonify({"success": True, "students": students})


@app.get("/api/directory/teachers")
@role_required("admin")
def teacher_directory():
    teachers = database.list_teachers()
    if teachers is None:
        return jsonify({"success": False, "message": "Could not load teachers"}), 500
    return jsonify({"success": True, "teachers": teachers})


@app.get("/api/admin/account")
@role_required("admin")
def admin_account():
    profile = database.get_admin_profile(session["principal_id"])
    if profile is None:
        return jsonify({"success": False, "message": "Could not load administrator account"}), 500
    return jsonify({"success": True, "admin": profile})


@app.put("/api/admin/account")
@role_required("admin")
def update_admin_account():
    data = request.get_json(silent=True)
    success, message = database.update_admin(session["principal_id"], data)
    if not success:
        return jsonify({"success": False, "message": message}), 400
    profile = database.get_admin_profile(session["principal_id"])
    session["display_name"] = profile["name"]
    return jsonify({"success": True, "message": message, "admin": profile})


@app.put("/api/directory/students/<roll_number>")
@role_required("admin", "teacher")
def edit_student(roll_number):
    data = request.get_json(silent=True)
    if session["role"] == "teacher":
        teacher = database.get_teacher_profile(session["principal_id"])
        if not database.teacher_can_access_student(session["principal_id"], roll_number):
            return jsonify({"success": False, "message": "Student is outside your assigned class"}), 403
        if not isinstance(data, dict) or teacher is None or str(data.get("class", "")).strip().casefold() != teacher["class"].casefold() or str(data.get("section", "")).strip().casefold() != teacher["section"].casefold():
            return jsonify({"success": False, "message": "Teachers may keep student records within their assigned class"}), 403
    success, message = database.update_student(roll_number, data)
    if not success:
        return jsonify({"success": False, "message": message}), 400
    camera.reload_embeddings()
    return jsonify({"success": True, "message": message})


@app.put("/api/directory/teachers/<teacher_id>")
@role_required("admin")
def edit_teacher(teacher_id):
    success, message = database.update_teacher(teacher_id, request.get_json(silent=True))
    if not success:
        code = 404 if message == "Teacher not found" else (
            409 if message in {"Email is already registered", "Teacher PIN is already in use"} else 400
        )
        return jsonify({"success": False, "message": message}), code
    camera.reload_embeddings()
    return jsonify({"success": True, "message": message})


@app.get("/api/classes")
@role_required("admin", "teacher")
def class_options():
    classes = database.get_class_options()
    if classes is None:
        return jsonify({"success": False, "message": "Could not load classes"}), 500
    return jsonify({"success": True, "classes": classes})


def _authorize_manual_update(action: str):
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return None, None, (jsonify({"success": False, "message": "Invalid attendance update"}), 400)

    if "authorization" in data:
        authorized, message, actor, status = database.authorize_staff_action(
            action, data.get("authorization"), source=request.remote_addr or "local"
        )
        if not authorized:
            logger.warning(f"Manual attendance authorization denied: action={action} status={status}")
            return None, None, (jsonify({"success": False, "message": message}), status)
        return data, actor.get("name", ""), None

    role = session.get("role")
    principal_id = session.get("principal_id")
    if not role or not principal_id:
        logger.warning(f"Unauthorized manual attendance blocked: action={action}")
        return None, None, (jsonify({"success": False, "message": "Enter a teacher PIN or administrator password to modify attendance"}), 401)
    if role not in {"teacher", "admin"}:
        return None, None, (jsonify({"success": False, "message": "Your account does not have permission for this action"}), 403)
    profile = database.get_user_profile(role, principal_id)
    if profile is None:
        session.clear()
        return None, None, (jsonify({"success": False, "message": "Your session is no longer valid"}), 401)
    return data, profile.get("name", ""), None


@app.get("/api/attendance/live")
def live_attendance_feed():
    today = datetime.now().astimezone().date().isoformat()
    students = database.get_all_student_attendance(today)
    if students is None:
        return jsonify({"success": False, "message": "Could not load live attendance"}), 500
    summary = database.get_attendance_summary("student", today)
    return jsonify({
        "success": True,
        "date": today,
        "summary": summary,
        "students": students,
    })


@app.post("/api/attendance/auto")
def automatic_student_attendance():
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({"success": False, "message": "Invalid request"}), 400
    current = camera.get_current_identification()
    if not current or current.get("status") != "known" or not current.get("roll_number"):
        return jsonify({"success": False, "message": "No recognized student in camera view"}), 404
    requested_roll = data.get("roll_number")
    if requested_roll is not None and str(requested_roll).strip() != current["roll_number"]:
        return jsonify({"success": False, "message": "Recognized student does not match request"}), 409
    roll_number = current["roll_number"]
    success, message = database.mark_attendance(roll_number, "student", overwrite_absent=True)
    if not success:
        status = 404 if message == "Student not found" else 500
        return jsonify({"success": False, "message": message}), status
    camera.mark_attendance_cached("student", roll_number)
    record = database.get_student_today_status(roll_number)
    return jsonify({
        "success": True,
        "message": message,
        "already_recorded": message == "Attendance already recorded",
        "attendance": record,
    }), 200


@app.get("/api/attendance/records")
@role_required("teacher", "admin")
def attendance_records():
    attendance_date = request.args.get("date", datetime.now().astimezone().date().isoformat())
    try:
        attendance_date = date.fromisoformat(attendance_date).isoformat()
    except (TypeError, ValueError):
        return jsonify({"success": False, "message": "Choose a valid date"}), 400
    records = database.get_all_student_attendance(attendance_date)
    if records is None:
        return jsonify({"success": False, "message": "Could not load attendance"}), 500
    return jsonify({
        "success": True,
        "date": attendance_date,
        "summary": database.get_attendance_summary("student", attendance_date),
        "students": records,
    })


@app.post("/api/attendance/status")
def update_attendance():
    data, actor_name, error_response = _authorize_manual_update("manual_student_attendance")
    if error_response is not None:
        return error_response
    target_date = data.get("date") or datetime.now().astimezone().date().isoformat()
    person_id = data.get("person_id")
    status = data.get("status")
    success, message = database.set_student_attendance(
        person_id, target_date, status, marked_by=actor_name
    )
    if not success:
        code = 404 if message == "Student not found" else 400
        return jsonify({"success": False, "message": message}), code
    camera.mark_attendance_cached("student", str(person_id).strip(), target_date)
    return jsonify({
        "success": True,
        "message": message,
        "summary": database.get_attendance_summary("student", target_date),
    })


@app.get("/api/teacher-attendance/records")
@role_required("teacher", "admin")
def teacher_attendance_records():
    attendance_date = request.args.get("date", datetime.now().astimezone().date().isoformat())
    try:
        attendance_date = date.fromisoformat(attendance_date).isoformat()
    except (TypeError, ValueError):
        return jsonify({"success": False, "message": "Choose a valid date"}), 400
    records = database.get_all_teacher_presence(attendance_date)
    if records is None:
        return jsonify({"success": False, "message": "Could not load teacher attendance"}), 500
    return jsonify({
        "success": True,
        "date": attendance_date,
        "summary": database.get_attendance_summary("teacher", attendance_date),
        "teachers": records,
    })


@app.post("/api/teacher-attendance/status")
def update_teacher_attendance():
    data, actor_name, error_response = _authorize_manual_update("manual_teacher_attendance")
    if error_response is not None:
        return error_response
    target_date = data.get("date") or datetime.now().astimezone().date().isoformat()
    teacher_id = data.get("teacher_id") or data.get("person_id")
    status = data.get("status")
    success, message = database.set_teacher_presence(
        teacher_id, target_date, status, marked_by=actor_name
    )
    if not success:
        code = 404 if message == "Teacher not found" else 400
        return jsonify({"success": False, "message": message}), code
    return jsonify({
        "success": True,
        "message": message,
        "summary": database.get_attendance_summary("teacher", target_date),
    })


@app.get("/api/analytics/attendance")
@role_required("teacher", "admin")
def attendance_analytics():
    scope = request.args.get("scope", "student")
    if scope not in {"student", "teacher"}:
        return jsonify({"success": False, "message": "Scope must be student or teacher"}), 400
    analytics = database.get_attendance_analytics(scope)
    if analytics is None:
        return jsonify({"success": False, "message": "Could not load analytics"}), 500
    return jsonify({"success": True, **analytics})


@app.get("/api/analytics/student/<roll_number>")
@role_required("teacher", "admin")
def student_analytics_history(roll_number):
    student = database.get_student_profile(roll_number)
    if student is None:
        return jsonify({"success": False, "message": "Student not found"}), 404
    history = database.get_student_attendance(roll_number)
    if history is None:
        return jsonify({"success": False, "message": "Could not load student history"}), 500
    return jsonify({"success": True, "student": student, "history": history})


@app.get("/api/analytics/teacher/<teacher_id>")
@role_required("teacher", "admin")
def teacher_analytics_history(teacher_id):
    teacher = database.get_teacher_profile(teacher_id)
    if teacher is None:
        return jsonify({"success": False, "message": "Teacher not found"}), 404
    history = database.get_teacher_presence_history(teacher_id)
    if history is None:
        return jsonify({"success": False, "message": "Could not load teacher history"}), 500
    return jsonify({"success": True, "teacher": teacher, "history": history})


@app.post("/api/scan")
def scan_person():
    success, result = camera.scan_face()
    if not success:
        return jsonify({"success": False, "message": result}), 400
    now = time.monotonic()
    token = uuid.uuid4().hex
    with pending_scans_lock:
        expired = [key for key, (created, _) in pending_scans.items() if now - created > 600]
        for key in expired:
            pending_scans.pop(key, None)
        pending_scans[token] = (now, result)
    logger.info("Face registration scan completed")
    return jsonify({"success": True, "scan_id": token, "message": "Face capture succeeded. Continue to authorize and finish."})


@app.get("/api/recognition/current")
def current_recognition():
    person = camera.get_current_identification()
    attendance = None
    if person and person.get("status") == "known" and person.get("roll_number"):
        overwrite = request.args.get("active") == "1"
        ok, message = database.mark_attendance(
            person["roll_number"], "student", overwrite_absent=overwrite
        )
        if ok:
            camera.mark_attendance_cached("student", person["roll_number"])
            record = database.get_student_today_status(person["roll_number"])
            if record is not None:
                attendance = {
                    **record,
                    "already_recorded": message == "Attendance already recorded",
                    "message": message,
                }
    return jsonify({"success": True, "person": person, "attendance": attendance})


@app.post("/api/enroll")
def enroll_person():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"success": False, "message": "Invalid form data"}), 400
    person_type = data.get("person_type")
    action = "add_teacher" if person_type == "teacher" else "add_student"
    if person_type not in {"teacher", "student"}:
        return jsonify({"success": False, "message": "Choose student or teacher"}), 400
    authorized, message, _actor, status = database.authorize_registration(
        action,
        data.get("authorization"),
        data.get("class"),
        data.get("section"),
        request.remote_addr or "local",
    )
    if not authorized:
        logger.warning(f"Registration authorization denied: action={action} status={status}")
        return jsonify({"success": False, "message": message}), status

    scan_id = data.get("scan_id")
    with pending_scans_lock:
        scan = pending_scans.get(scan_id)
        if scan is not None and time.monotonic() - scan[0] > 600:
            pending_scans.pop(scan_id, None)
            scan = None
    if scan is None:
        return jsonify({"success": False, "message": "Please scan the face again before saving"}), 400

    data.pop("authorization", None)
    data["embedding"] = scan[1]
    success, message = database.add_teacher(data) if person_type == "teacher" else database.add_student(data)
    if success:
        with pending_scans_lock:
            pending_scans.pop(scan_id, None)
        camera.reload_embeddings()
        logger.info(f"Person registration completed: type={person_type}")
        return jsonify({"success": True, "message": message}), 201
    status = 409 if message in {
        "Roll number already exists", "Teacher PIN is already in use",
        "Employee ID already exists", "Email is already registered"
    } else (500 if message == "Database error" else 400)
    return jsonify({"success": False, "message": message}), status


@app.delete("/api/directory/students/<roll_number>")
def remove_student(roll_number):
    data = request.get_json(silent=True)
    credentials = data.get("authorization") if isinstance(data, dict) else None
    authorized, message, _actor, status = database.authorize_registration(
        "remove_student", credentials, source=request.remote_addr or "local"
    )
    if not authorized:
        logger.warning(f"Student removal authorization denied: status={status}")
        return jsonify({"success": False, "message": message}), status
    success, message = database.delete_student(roll_number)
    if not success:
        return jsonify({"success": False, "message": message}), 404 if message == "Student not found" else 400
    camera.clear_attendance_cache("student", roll_number)
    camera.reload_embeddings()
    logger.info("Student removal completed")
    return jsonify({"success": True, "message": message})
