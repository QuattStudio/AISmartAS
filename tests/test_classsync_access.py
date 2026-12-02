import importlib
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))

# Keep import-time database initialization away from the project database.
_import_db_temp = tempfile.TemporaryDirectory()
_previous_db_setting = os.environ.get("AISSMARTAS_DATABASE")
os.environ["AISSMARTAS_DATABASE"] = str(Path(_import_db_temp.name) / "frontend-import.db")

from core.setup import run_initial_admin_setup
from database.database import DataBaseSystem
from server import ServerSystem, server as api_server
from vision.camera import Camera

frontend = importlib.import_module("frontend.app")

if _previous_db_setting is None:
    os.environ.pop("AISSMARTAS_DATABASE", None)
else:
    os.environ["AISSMARTAS_DATABASE"] = _previous_db_setting


ADMIN_EMAIL = "admin@classsync.test"
ADMIN_PASSWORD = "Initial#Password1"
TEST_EMBEDDING = [0.125] * 512


class InitialSetupTests(unittest.TestCase):
    def test_first_admin_setup_runs_once_and_hashes_password(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            database = DataBaseSystem(Path(temp_dir) / "fresh.db")
            database.init()
            inputs = iter(["Morgan Lee", ADMIN_EMAIL, "9876543210"])
            passwords = iter([ADMIN_PASSWORD, ADMIN_PASSWORD])
            self.assertTrue(run_initial_admin_setup(
                database, lambda _: next(inputs), lambda _: next(passwords), lambda _: None
            ))
            self.assertTrue(database.setup_status()["initialized"])
            self.assertIsNotNone(database.authenticate_admin(ADMIN_EMAIL, ADMIN_PASSWORD))
            self.assertIsNone(database.authenticate_admin(ADMIN_EMAIL, "wrong-password"))


class TeacherAttendanceWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = DataBaseSystem(Path(self.temp_dir.name) / "classsync.db")
        self.database.init()
        created, message = self.database.create_initial_admin(
            "Morgan Lee", ADMIN_EMAIL, "9876543210", ADMIN_PASSWORD
        )
        self.assertTrue(created, message)

        self.old_database = frontend.database
        self.old_scan = frontend.camera.scan_face
        self.old_reload = frontend.camera.reload_embeddings
        self.old_faces = list(frontend.camera._faces)
        self.old_pending_scans = dict(frontend.pending_scans)
        frontend.database = self.database
        frontend.camera.scan_face = lambda: (True, TEST_EMBEDDING)
        frontend.camera.reload_embeddings = lambda: None
        frontend.pending_scans.clear()
        self.client = frontend.app.test_client()

    def tearDown(self):
        frontend.database = self.old_database
        frontend.camera.scan_face = self.old_scan
        frontend.camera.reload_embeddings = self.old_reload
        frontend.camera._faces = self.old_faces
        frontend.pending_scans.clear()
        frontend.pending_scans.update(self.old_pending_scans)
        self.temp_dir.cleanup()

    def teacher_form(self, name="Asha Rao", pin="4321"):
        safe_name = name.lower().replace(" ", ".")
        return {
            "person_type": "teacher", "name": name,
            "email": safe_name + "@classsync.test", "phone": "9876543210",
            "subject": "Mathematics", "pin": pin,
        }

    def student_form(self, roll="801", name="Riya Sen"):
        return {"person_type": "student", "name": name, "roll_number": roll}

    def scan(self):
        response = self.client.post("/api/scan", json={})
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()["scan_id"]

    def enroll(self, record, authorization=None):
        record = dict(record)
        record["scan_id"] = self.scan()
        if authorization is not None:
            record["authorization"] = authorization
        return self.client.post("/api/enroll", json=record)

    def admin_authorization(self, password=ADMIN_PASSWORD):
        return {"role": "admin", "identifier": ADMIN_EMAIL, "password": password}

    def teacher_authorization(self, pin="4321"):
        return {"role": "teacher", "pin": pin}

    def login_teacher(self, pin="4321"):
        return self.client.post("/api/auth/login", json={"role": "teacher", "pin": pin})

    def test_teacher_registration_saves_contact_details_and_requires_admin_authorization(self):
        denied = self.enroll(self.teacher_form(), self.teacher_authorization())
        self.assertEqual(denied.status_code, 403)

        wrong_admin = self.enroll(self.teacher_form(), self.admin_authorization("wrong-password"))
        self.assertEqual(wrong_admin.status_code, 401)

        registered = self.enroll(self.teacher_form(), self.admin_authorization())
        self.assertEqual(registered.status_code, 201, registered.get_json())
        with self.database.connect() as conn:
            teacher = conn.execute(
                "SELECT name, teacher_id, email, phone, subject, password_salt, password_hash, pin_hash FROM teachers"
            ).fetchone()
        self.assertEqual(teacher["name"], "Asha Rao")
        self.assertTrue(teacher["teacher_id"])
        self.assertEqual(teacher["email"], "asha.rao@classsync.test")
        self.assertEqual(teacher["phone"], "9876543210")
        self.assertEqual(teacher["subject"], "Mathematics")
        self.assertIsNone(teacher["password_salt"])
        self.assertIsNone(teacher["password_hash"])
        self.assertNotEqual(teacher["pin_hash"], "4321")
        self.assertEqual(self.database.authenticate_teacher("4321")["name"], "Asha Rao")
        self.assertIsNone(self.database.authenticate_teacher("4322"))

        duplicate_pin = self.enroll(self.teacher_form(name="Another Teacher"), self.admin_authorization())
        self.assertEqual(duplicate_pin.status_code, 409, duplicate_pin.get_json())
        duplicate_email_form = self.teacher_form(name="Asha Rao Duplicate", pin="5432")
        duplicate_email_form["email"] = "asha.rao@classsync.test"
        duplicate_email = self.enroll(duplicate_email_form, self.admin_authorization())
        self.assertEqual(duplicate_email.status_code, 409, duplicate_email.get_json())

    def test_attendance_and_roster_apis_require_teacher_session(self):
        self.assertEqual(self.client.get("/api/attendance/records").status_code, 401)
        self.assertEqual(self.client.post("/api/attendance/status", json={}).status_code, 401)
        self.assertEqual(self.client.get("/api/directory/students").status_code, 401)

        self.assertEqual(self.enroll(self.teacher_form(), self.admin_authorization()).status_code, 201)
        self.assertEqual(self.login_teacher().status_code, 200)

        student_form = self.student_form()
        student_form.update({
            "class": "10", "section": "A", "father_name": "Arun Sen",
            "mother_name": "Mina Sen", "date_of_birth": "2012-04-13",
            "stream": "PCM", "optional_sub": "Computer Science",
            "optional_sub_2": "Art", "language_lit": "English",
        })
        created = self.enroll(student_form, self.teacher_authorization())
        self.assertEqual(created.status_code, 201, created.get_json())
        student = self.database.get_student_profile("801")
        self.assertEqual(student["name"], "Riya Sen")
        self.assertEqual(student["father_name"], "Arun Sen")
        self.assertEqual(student["class"], "10")
        self.assertEqual(student["section"], "A")
        self.assertEqual(student["optional_sub_2"], "Art")

        records = self.client.get("/api/attendance/records?date=2026-11-27")
        self.assertEqual(records.status_code, 200, records.get_json())
        self.assertEqual(records.get_json()["students"][0]["roll_number"], "801")
        corrected = self.client.post("/api/attendance/status", json={
            "date": "2026-11-27", "person_id": "801", "status": "present",
        })
        self.assertEqual(corrected.status_code, 200, corrected.get_json())
        refreshed = self.client.get("/api/attendance/records?date=2026-11-27")
        self.assertEqual(refreshed.get_json()["students"][0]["status"], "present")

        admin_client = frontend.app.test_client()
        self.assertEqual(admin_client.post("/api/auth/login", json={
            "role": "admin", "identifier": ADMIN_EMAIL, "password": ADMIN_PASSWORD,
        }).status_code, 200)
        self.assertEqual(admin_client.get("/api/attendance/records").status_code, 403)

    def test_student_removal_requires_authorization_and_cleans_attendance_and_embedding(self):
        self.assertEqual(self.enroll(self.teacher_form(), self.admin_authorization()).status_code, 201)
        self.assertEqual(self.login_teacher().status_code, 200)
        self.assertEqual(self.enroll(self.student_form(), self.teacher_authorization()).status_code, 201)
        self.assertTrue(self.database.set_student_attendance("801", "2026-11-27", "present")[0])

        unauthorized = self.client.delete("/api/directory/students/801", json={})
        self.assertEqual(unauthorized.status_code, 401)
        removed = self.client.delete("/api/directory/students/801", json={
            "authorization": self.teacher_authorization(),
        })
        self.assertEqual(removed.status_code, 200, removed.get_json())
        self.assertIsNone(self.database.get_student_profile("801"))
        self.assertEqual(self.database.get_all_student_attendance("2026-11-27"), [])
        self.assertNotIn("801", [item["roll_number"] for item in self.database.get_embeddings()])

    def test_student_roll_numbers_remain_unique(self):
        self.assertEqual(self.enroll(self.student_form(), self.admin_authorization()).status_code, 201)
        duplicate = self.enroll(
            self.student_form(name="Another Student"), self.admin_authorization()
        )
        self.assertEqual(duplicate.status_code, 409, duplicate.get_json())
        self.assertEqual(len(self.database.list_students()), 1)

    def test_camera_identification_reports_students_and_unknown_faces(self):
        camera = Camera()
        camera._faces = [(0, 0, 80, 90, "Riya Sen", 0.08, ("student", "801"))]
        self.assertEqual(camera.get_current_identification(), {
            "status": "known", "name": "Riya Sen", "roll_number": "801",
        })
        camera._faces = [(0, 0, 80, 90, "Asha Rao", 0.08, ("teacher", "teacher-id"))]
        self.assertIsNone(camera.get_current_identification())
        camera._faces = [(0, 0, 80, 90, "Unknown", 0.95, None)]
        self.assertEqual(camera.get_current_identification(), {
            "status": "unknown", "name": "Unknown Person", "roll_number": None,
        })

    def test_teacher_directory_keeps_contact_details_and_allows_pin_reset(self):
        self.assertEqual(self.enroll(self.teacher_form(), self.admin_authorization()).status_code, 201)
        admin_client = frontend.app.test_client()
        self.assertEqual(admin_client.post("/api/auth/login", json={
            "role": "admin", "identifier": ADMIN_EMAIL, "password": ADMIN_PASSWORD,
        }).status_code, 200)
        teachers = admin_client.get("/api/directory/teachers")
        self.assertEqual(teachers.status_code, 200)
        teacher = teachers.get_json()["teachers"][0]
        self.assertEqual(teacher["email"], "asha.rao@classsync.test")
        self.assertEqual(teacher["phone"], "9876543210")
        updated = admin_client.put("/api/directory/teachers/" + teacher["teacher_id"], json={
            "name": "Asha Rao", "email": "asha.updated@classsync.test",
            "phone": "9876543210", "subject": "Science", "pin": "6789",
        })
        self.assertEqual(updated.status_code, 200, updated.get_json())
        self.assertIsNone(self.database.authenticate_teacher("4321"))
        self.assertEqual(self.database.authenticate_teacher("6789")["email"], "asha.updated@classsync.test")

    def test_recognition_api_returns_database_identity_and_unknown_status(self):
        self.assertEqual(self.enroll(self.student_form(), self.admin_authorization()).status_code, 201)
        camera = frontend.camera
        records = self.database.get_embeddings()
        known = {
            f"student:{item['person_id']}": {
                "name": item["name"],
                "embedding": np.asarray(item["embedding"], dtype=np.float32),
                "person_type": item["person_type"],
                "attendance_id": item["roll_number"],
            }
            for item in records
        }
        label, distance, target = camera._match_face(np.asarray(TEST_EMBEDDING, dtype=np.float32), known)
        self.assertEqual(label, "Riya Sen")
        self.assertLess(distance, 0.001)
        self.assertEqual(target, ("student", "801"))
        camera._faces = [(0, 0, 80, 90, label, distance, target)]
        recognized = self.client.get("/api/recognition/current")
        self.assertEqual(recognized.get_json()["person"], {
            "status": "known", "name": "Riya Sen", "roll_number": "801",
        })

        unknown_embedding = np.zeros(512, dtype=np.float32)
        unknown_embedding[0] = 1.0
        unknown_label, unknown_distance, unknown_target = camera._match_face(unknown_embedding, known)
        self.assertEqual(unknown_label, "Unknown")
        self.assertIsNone(unknown_target)
        camera._faces = [(0, 0, 80, 90, unknown_label, unknown_distance, unknown_target)]
        unknown = self.client.get("/api/recognition/current")
        self.assertEqual(unknown.get_json()["person"], {
            "status": "unknown", "name": "Unknown Person", "roll_number": None,
        })


class ApiServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory()
        cls.db_path = Path(cls.temp_dir.name) / "api.db"
        cls.database = DataBaseSystem(cls.db_path)
        cls.database.init()
        cls.database.create_initial_admin("Morgan Lee", ADMIN_EMAIL, "9876543210", ADMIN_PASSWORD)
        cls.system = ServerSystem(db_path=cls.db_path)
        cls.client = api_server.test_client()
        cls.service_headers = {"X-ClassSync-Service": cls.database.get_service_token()}

    @classmethod
    def tearDownClass(cls):
        cls.temp_dir.cleanup()

    def test_camera_api_is_service_authenticated_and_automatic_attendance_still_works(self):
        student = {
            "person_type": "student", "name": "Kai Patel", "roll_number": "802",
            "embedding": TEST_EMBEDDING,
            "authorization": {"role": "admin", "identifier": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
        }
        registered = self.client.post("/api/registration", json=student)
        self.assertEqual(registered.status_code, 201, registered.get_json())
        self.assertEqual(self.system._database.get_student_profile("802")["name"], "Kai Patel")

        self.assertEqual(self.client.get("/api/students/embeddings").status_code, 401)
        embeddings = self.client.get("/api/students/embeddings", headers=self.service_headers)
        self.assertEqual(embeddings.status_code, 200, embeddings.get_json())
        self.assertEqual(embeddings.get_json()["count"], 1)
        camera = Camera()
        known = {
            "student:802": {
                "name": "Kai Patel", "embedding": np.asarray(TEST_EMBEDDING, dtype=np.float32),
                "person_type": "student", "attendance_id": "802",
            }
        }
        label, distance, attendance_target = camera._match_face(
            np.asarray(TEST_EMBEDDING, dtype=np.float32), known
        )
        self.assertEqual(label, "Kai Patel")
        self.assertLess(distance, 0.001)
        self.assertEqual(attendance_target, ("student", "802"))

        denied = self.client.post("/api/attendance", json={"person_id": "802", "person_type": "student"})
        self.assertEqual(denied.status_code, 401)
        marked = self.client.post("/api/attendance", json={
            "person_id": "802", "person_type": "student",
        }, headers=self.service_headers)
        self.assertEqual(marked.status_code, 200, marked.get_json())
        duplicate = self.client.post("/api/attendance", json={
            "person_id": "802", "person_type": "student",
        }, headers=self.service_headers)
        self.assertEqual(duplicate.status_code, 200, duplicate.get_json())
        self.assertIn("already recorded", duplicate.get_json()["message"].lower())
        self.assertEqual(self.client.get("/api/attendance/today").status_code, 401)


if __name__ == "__main__":
    unittest.main()
