
from datetime import datetime
import hmac
import logging
import sys
import time

from flask import Flask, g, request, jsonify

from database.database import DATABASE_PATH, DataBaseSystem
from core.paths import project_path
from core.setup import run_initial_admin_setup

logger = logging.getLogger(__name__)


def configure_logging() -> None:
    log_dir = project_path("resources", "logs")
    log_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = log_dir / f"api_{stamp}.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
        force=True,
    )

ACTUAL_DB_PATH = DATABASE_PATH
server = Flask(__name__)


@server.before_request
def begin_api_request():
    g.request_started = time.perf_counter()
    if request.path not in {"/api/attendance", "/api/students/embeddings"}:
        return None
    expected = server.config.get("SERVICE_TOKEN")
    provided = request.headers.get("X-ClassSync-Service", "")
    if not expected or not hmac.compare_digest(provided, expected):
        route = request.url_rule.rule if request.url_rule else request.endpoint
        logger.warning(f"Internal API access denied: {request.method} {route}")
        return jsonify({"success": False, "message": "This endpoint is available to the camera service only"}), 401


@server.after_request
def finish_api_request(response):
    elapsed_ms = (time.perf_counter() - getattr(g, "request_started", time.perf_counter())) * 1000
    route = request.url_rule.rule if request.url_rule else request.endpoint
    logger.info(f"API {request.method} {route} status={response.status_code} elapsed_ms={elapsed_ms:.1f}")
    return response


class ServerSystem:

    def __init__(self, db_path=None):
        self._database = DataBaseSystem(path=db_path or ACTUAL_DB_PATH)
        # self._database = DataBaseSystem()
        self._database.init()
        server.config["DATABASE_SYSTEM"] = self._database
        server.config["SERVICE_TOKEN"] = self._database.get_service_token()

        server.add_url_rule(
            "/api/registration",
            view_func=self.registration,
            methods=["POST"]
        )

        server.add_url_rule(
            "/api/students/embeddings",
            view_func=self.get_embeddings,
            methods=["GET"]
        )

        server.add_url_rule(
            "/api/attendance",
            view_func=self.attendance,
            methods=["POST"]
        )

        server.add_url_rule(
            "/api/attendance/today",
            view_func=self.today_attendance,
            methods=["GET"]
        )

        logger.info("Server initialized successfully")

    def registration(self):

        data = request.get_json(silent=True)

        if not isinstance(data, dict):
            return jsonify({
                "success": False,
                "message": "Invalid JSON"
            }), 400

        person_type = data.get("person_type", "student")
        if person_type not in {"student", "teacher"}:
            return jsonify({
                "success": False,
                "message": "Person type must be student or teacher"
            }), 400

        action = "add_teacher" if person_type == "teacher" else "add_student"
        authorized, message, _actor, status = self._database.authorize_registration(
            action,
            data.pop("authorization", None),
            data.get("class"),
            data.get("section"),
            request.remote_addr or "local",
        )
        if not authorized:
            logger.warning(f"Registration authorization denied: action={action} status={status}")
            return jsonify({"success": False, "message": message}), status

        if person_type == "teacher":
            success, message = self._database.add_teacher(data)
        elif person_type == "student":
            success, message = self._database.add_student(data)

        if not success:
            status = 409 if message in {
                "Roll number already exists", "Teacher PIN is already in use",
                "Employee ID already exists", "Email is already registered"
            } else (500 if message == "Database error" else 400)

            return jsonify({
                "success": False,
                "message": message
            }), status

        logger.info(f"Registration completed through API: person_type={person_type}")
        return jsonify({
            "success": True,
            "message": message,
            "person_type": person_type,
            "person_id": data.get("teacher_id") if person_type == "teacher" else data["roll_number"]
        }), 201

    def get_embeddings(self):

        students = self._database.get_embeddings()

        if students is None:
            return jsonify({
                "success": False,
                "message": "Could not retrieve embeddings"
            }), 500

        return jsonify({
            "success": True,
            "count": len(students),
            "students": students
        }), 200

    def today_attendance(self):
        logger.warning("Attendance listing request denied: teacher web session required")
        return jsonify({"success": False, "message": "Sign in as a teacher in the attendance app"}), 401

    def attendance(self):

        data = request.get_json(silent=True)

        if not isinstance(data, dict):
            return jsonify({
                "success": False,
                "message": "Invalid JSON"
            }), 400

        person_type = data.get("person_type", "student")
        person_id = data.get("person_id", data.get("roll_number"))

        success, message = self._database.mark_attendance(
            person_id,
            person_type,
        )

        if not success:
            status = 404 if message in {"Student not found", "Teacher not found"} else (
                500 if message == "Database error" else 400
            )

            return jsonify({
                "success": False,
                "message": message
            }), status

        return jsonify({
            "success": True,
            "message": message,
            "person_type": person_type,
            "person_id": person_id
        }), 200


if __name__ == "__main__":

    configure_logging()

    try:
        server_system = ServerSystem()
        if not run_initial_admin_setup(server_system._database):
            logger.error("Administrator setup did not complete; API server startup cancelled")
            raise SystemExit(1)

        logger.info("ClassSync API listening at http://127.0.0.1:5000")
        server.run(
            host="127.0.0.1",
            port=5000,
            debug=False,
            threaded=True,
            use_reloader=False,
        )
    except KeyboardInterrupt:
        logger.info("ClassSync API server stopped")
    finally:
        logging.shutdown()



