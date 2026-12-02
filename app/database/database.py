
import sqlite3
import json
import hashlib
import hmac
import re
import secrets
import os
import threading
import time
from contextlib import contextmanager

from pathlib import Path
from datetime import date, datetime

import logging

from core.paths import project_path

logger = logging.getLogger(__name__)


DATABASE_PATH = Path(
    os.environ.get("AISSMARTAS_DATABASE")
    or project_path("resources", "database", "registration.db")
)
TEACHER_PIN_ITERATIONS = 310_000


STUDENT_FIELDS = [
    "name",
    "father_name",
    "mother_name",
    "date_of_birth",
    "roll_number",
    "class",
    "section",
    "stream",
    "optional_sub",
    "optional_sub_2",
    "language_lit",
]


class DataBaseSystem:
    def __init__(self, path=DATABASE_PATH):
        resolved_path = Path(path)
        self._path = resolved_path if resolved_path.is_absolute() else project_path(*resolved_path.parts)
        self._registration_auth_lock = threading.Lock()
        self._registration_auth_failures = {}

    @contextmanager
    def connect(self):
        self._path.parent.mkdir(parents=True, exist_ok=True)

        conn = sqlite3.connect(self._path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init(self):
        with self.connect() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS students (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,

                    name TEXT NOT NULL,
                    father_name TEXT NOT NULL,
                    mother_name TEXT NOT NULL,
                    date_of_birth TEXT NOT NULL,

                    roll_number TEXT UNIQUE NOT NULL,

                    class TEXT NOT NULL,
                    section TEXT NOT NULL,
                    stream TEXT NOT NULL,

                    optional_sub TEXT DEFAULT '',
                    optional_sub_2 TEXT DEFAULT '',
                    language_lit TEXT DEFAULT '',
                    embedding TEXT NOT NULL,
                    password_salt TEXT,
                    password_hash TEXT
                );

                CREATE TABLE IF NOT EXISTS attendance (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,

                    student_id INTEGER NOT NULL,

                    attendance_date TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'present',

                    FOREIGN KEY(student_id)
                        REFERENCES students(id),

                    UNIQUE(student_id, attendance_date)
                );

                CREATE TABLE IF NOT EXISTS teachers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    teacher_id TEXT UNIQUE NOT NULL,
                    name TEXT NOT NULL,
                    subject TEXT DEFAULT '',
                    phone TEXT NOT NULL DEFAULT '',
                    email TEXT NOT NULL DEFAULT '',
                    assigned_class TEXT NOT NULL DEFAULT '',
                    assigned_section TEXT NOT NULL DEFAULT '',
                    password_salt TEXT,
                    password_hash TEXT,
                    pin_salt TEXT,
                    pin_hash TEXT,
                    embedding TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS administrators (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    phone TEXT NOT NULL,
                    password_salt TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS app_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS teacher_attendance (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    teacher_id INTEGER NOT NULL,
                    attendance_date TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'present',
                    source TEXT NOT NULL DEFAULT 'manual',
                    marked_by TEXT NOT NULL DEFAULT '',
                    FOREIGN KEY(teacher_id) REFERENCES teachers(id),
                    UNIQUE(teacher_id, attendance_date)
                );

                CREATE INDEX IF NOT EXISTS
                    idx_attendance_date
                    ON attendance(attendance_date);

                CREATE INDEX IF NOT EXISTS
                    idx_teacher_attendance_date
                    ON teacher_attendance(attendance_date);
            """)

            # Upgrade databases created by the earlier registration prototype.
            # That schema used `dob` and did not store face embeddings.
            student_columns = {
                row[1]
                for row in conn.execute("PRAGMA table_info(students)")
            }

            if "date_of_birth" not in student_columns and "dob" in student_columns:
                conn.execute(
                    "ALTER TABLE students RENAME COLUMN dob TO date_of_birth"
                )
                student_columns.remove("dob")
                student_columns.add("date_of_birth")

            if "embedding" not in student_columns:
                conn.execute(
                    "ALTER TABLE students ADD COLUMN embedding TEXT"
                )
                student_columns.add("embedding")
            if "optional_sub_2" not in student_columns:
                conn.execute("ALTER TABLE students ADD COLUMN optional_sub_2 TEXT DEFAULT ''")

            attendance_columns = {
                row[1] for row in conn.execute("PRAGMA table_info(attendance)")
            }
            if "status" not in attendance_columns:
                conn.execute(
                    "ALTER TABLE attendance ADD COLUMN status TEXT NOT NULL DEFAULT 'present'"
                )
            if "source" not in attendance_columns:
                conn.execute(
                    "ALTER TABLE attendance ADD COLUMN source TEXT NOT NULL DEFAULT 'auto'"
                )
            if "marked_by" not in attendance_columns:
                conn.execute(
                    "ALTER TABLE attendance ADD COLUMN marked_by TEXT NOT NULL DEFAULT ''"
                )

            teacher_attendance_columns = {
                row[1] for row in conn.execute("PRAGMA table_info(teacher_attendance)")
            }
            if "status" not in teacher_attendance_columns:
                conn.execute(
                    "ALTER TABLE teacher_attendance ADD COLUMN status TEXT NOT NULL DEFAULT 'present'"
                )
            if "source" not in teacher_attendance_columns:
                conn.execute(
                    "ALTER TABLE teacher_attendance ADD COLUMN source TEXT NOT NULL DEFAULT 'manual'"
                )
            if "marked_by" not in teacher_attendance_columns:
                conn.execute(
                    "ALTER TABLE teacher_attendance ADD COLUMN marked_by TEXT NOT NULL DEFAULT ''"
                )

            teacher_columns = {
                row[1] for row in conn.execute("PRAGMA table_info(teachers)")
            }
            teacher_migrations = {
                "phone": "TEXT NOT NULL DEFAULT ''",
                "email": "TEXT NOT NULL DEFAULT ''",
                "assigned_class": "TEXT NOT NULL DEFAULT ''",
                "assigned_section": "TEXT NOT NULL DEFAULT ''",
                "password_salt": "TEXT",
                "password_hash": "TEXT",
                "pin_salt": "TEXT",
                "pin_hash": "TEXT",
            }
            for column, definition in teacher_migrations.items():
                if column not in teacher_columns:
                    conn.execute(
                        f"ALTER TABLE teachers ADD COLUMN {column} {definition}"
                    )
            duplicate_emails = conn.execute("""
                SELECT COUNT(*) FROM (
                    SELECT lower(email) FROM teachers
                    WHERE email IS NOT NULL AND trim(email) != ''
                    GROUP BY lower(email) HAVING COUNT(*) > 1
                )
            """).fetchone()[0]
            if not duplicate_emails:
                conn.execute("""
                    CREATE UNIQUE INDEX IF NOT EXISTS idx_teachers_email_unique
                    ON teachers(lower(email)) WHERE email IS NOT NULL AND trim(email) != ''
                """)

            student_columns = {
                row[1] for row in conn.execute("PRAGMA table_info(students)")
            }
            for column in ("password_salt", "password_hash"):
                if column not in student_columns:
                    conn.execute(f"ALTER TABLE students ADD COLUMN {column} TEXT")

            # Earlier browser builds stored the four-digit teacher PIN in the
            # password columns. Preserve those credentials as PIN hashes.
            conn.execute("""
                UPDATE teachers
                SET pin_salt = password_salt, pin_hash = password_hash
                WHERE pin_salt IS NULL AND password_salt IS NOT NULL
                  AND password_hash IS NOT NULL
            """)

            admin_count = conn.execute(
                "SELECT COUNT(*) FROM administrators"
            ).fetchone()[0]
            if admin_count:
                conn.execute(
                    "INSERT OR REPLACE INTO app_meta (key, value) VALUES ('initialized', '1')"
                )

        logger.info("Database initialized successfully")

    # --------------------------------------------------
    # ACCOUNTS, SETUP, AND AUTHENTICATION
    # --------------------------------------------------

    @staticmethod
    def _new_secret_hash(secret: str):
        salt = secrets.token_bytes(16)
        digest = hashlib.pbkdf2_hmac(
            "sha256", secret.encode("utf-8"), salt, TEACHER_PIN_ITERATIONS
        )
        return salt.hex(), digest.hex()

    @staticmethod
    def _matches_secret(secret: str, salt_hex: str | None, digest_hex: str | None):
        if not isinstance(secret, str) or not salt_hex or not digest_hex:
            return False
        try:
            actual = hashlib.pbkdf2_hmac(
                "sha256", secret.encode("utf-8"), bytes.fromhex(salt_hex),
                TEACHER_PIN_ITERATIONS
            ).hex()
            return hmac.compare_digest(actual, digest_hex)
        except (ValueError, TypeError):
            return False

    @staticmethod
    def _valid_email(email):
        return isinstance(email, str) and bool(
            re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email.strip())
        )

    @staticmethod
    def _valid_password(password):
        return isinstance(password, str) and 8 <= len(password) <= 128

    @staticmethod
    def _email_exists(conn, email, except_teacher_id=None):
        email = email.strip()
        admin = conn.execute(
            "SELECT 1 FROM administrators WHERE email = ? COLLATE NOCASE",
            (email,),
        ).fetchone()
        if admin:
            return True
        if except_teacher_id:
            teacher = conn.execute("""
                SELECT 1 FROM teachers
                WHERE email = ? COLLATE NOCASE AND teacher_id != ?
            """, (email, except_teacher_id)).fetchone()
        else:
            teacher = conn.execute(
                "SELECT 1 FROM teachers WHERE email = ? COLLATE NOCASE", (email,)
            ).fetchone()
        return teacher is not None

    def setup_status(self):
        try:
            with self.connect() as conn:
                row = conn.execute(
                    "SELECT value FROM app_meta WHERE key = 'initialized'"
                ).fetchone()
                count = conn.execute(
                    "SELECT COUNT(*) FROM administrators"
                ).fetchone()[0]
            return {"initialized": bool(count) or (row is not None and row["value"] == "1")}
        except sqlite3.Error as error:
            logger.error(f"Setup state error: {error}")
            return {"initialized": False}

    def get_service_token(self):
        """Return a local-only credential used by the camera worker API client."""
        try:
            with self.connect() as conn:
                row = conn.execute(
                    "SELECT value FROM app_meta WHERE key = 'service_token'"
                ).fetchone()
                if row:
                    return row["value"]
                token = secrets.token_urlsafe(32)
                conn.execute(
                    "INSERT OR IGNORE INTO app_meta (key, value) VALUES ('service_token', ?)",
                    (token,),
                )
                row = conn.execute(
                    "SELECT value FROM app_meta WHERE key = 'service_token'"
                ).fetchone()
            logger.info("Local camera service credential initialized")
            return row["value"] if row else token
        except sqlite3.Error as error:
            logger.error(f"Local camera service credential error: {error}")
            return None

    def create_initial_admin(self, name, email, phone, password):
        if not isinstance(name, str) or not name.strip():
            return False, "Enter the administrator's name"
        if not self._valid_email(email):
            return False, "Enter a valid email address"
        if not isinstance(phone, str) or not re.fullmatch(r"\d{10}", phone.strip()):
            return False, "Phone number must be exactly 10 digits"
        if not self._valid_password(password):
            return False, "Password must be 8 to 128 characters"
        salt, digest = self._new_secret_hash(password)
        try:
            with self.connect() as conn:
                initialized = conn.execute(
                    "SELECT value FROM app_meta WHERE key = 'initialized'"
                ).fetchone()
                if initialized and initialized["value"] == "1":
                    return False, "Initial setup has already been completed"
                if conn.execute("SELECT COUNT(*) FROM administrators").fetchone()[0]:
                    conn.execute(
                        "INSERT OR REPLACE INTO app_meta (key, value) VALUES ('initialized', '1')"
                    )
                    return False, "An administrator already exists"
                if self._email_exists(conn, email):
                    return False, "Email is already registered"
                conn.execute("""
                    INSERT INTO administrators (name, email, phone, password_salt, password_hash, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    name.strip(), email.strip().lower(), phone.strip(), salt, digest,
                    datetime.now().astimezone().isoformat(),
                ))
                conn.execute(
                    "INSERT OR REPLACE INTO app_meta (key, value) VALUES ('initialized', '1')"
                )
            logger.info("Initial administrator account created")
            return True, "Administrator account created"
        except sqlite3.IntegrityError:
            return False, "Email is already registered"
        except sqlite3.Error as error:
            logger.error(f"Initial administrator setup error: {error}")
            return False, "Database error"

    def authenticate_admin(self, email, password):
        if not self._valid_email(email) or not isinstance(password, str):
            return None
        try:
            with self.connect() as conn:
                row = conn.execute("""
                    SELECT id, name, email, password_salt, password_hash
                    FROM administrators WHERE email = ? COLLATE NOCASE
                """, (email.strip(),)).fetchone()
            if row and self._matches_secret(password, row["password_salt"], row["password_hash"]):
                return {"id": str(row["id"]), "name": row["name"], "email": row["email"]}
        except sqlite3.Error as error:
            logger.error(f"Administrator sign-in error: {error}")
        return None

    def authenticate_teacher(self, pin, password=None):
        """Authenticate a teacher using their 4-digit PIN."""
        if not isinstance(pin, str) or not re.fullmatch(r"\d{4}", pin):
            return None
        try:
            with self.connect() as conn:
                rows = conn.execute("""
                    SELECT teacher_id, name, email, subject, assigned_class,
                           assigned_section, pin_salt, pin_hash
                    FROM teachers WHERE pin_hash IS NOT NULL
                    ORDER BY id
                """).fetchall()
            matches = []
            for row in rows:
                if self._matches_secret(pin, row["pin_salt"], row["pin_hash"]):
                    matches.append({
                        "id": row["teacher_id"], "name": row["name"],
                        "email": row["email"], "subject": row["subject"],
                        "class": row["assigned_class"], "section": row["assigned_section"],
                    })
            return matches[0] if len(matches) == 1 else None
        except sqlite3.Error as error:
            logger.error(f"Teacher sign-in error: {error}")
            return None

    def _verify_staff_credentials(self, action, credentials, allow_teacher=True, source=None):
        """Verify teacher PIN or admin credentials with per-source rate limiting."""
        if not isinstance(credentials, dict):
            return False, "Authorization credentials are required", None, 401

        role = credentials.get("role")
        identifier = credentials.get("identifier", "")
        password = credentials.get("password", "")
        pin = credentials.get("pin", "")

        if not allow_teacher and role != "admin":
            return False, "Only the main administrator can perform this action", None, 403
        if role not in {"admin", "teacher"}:
            return False, "This action requires a teacher PIN or administrator password", None, 403

        attempt_key = f"{action}:{role}:{source or 'local'}"
        now = time.monotonic()
        with self._registration_auth_lock:
            attempts, blocked_until = self._registration_auth_failures.get(attempt_key, (0, 0))
            if blocked_until > now:
                return False, "Too many incorrect attempts. Try again in a minute.", None, 429
            if blocked_until:
                attempts = 0
                self._registration_auth_failures[attempt_key] = (0, 0)

        if role == "admin":
            actor = (
                self.authenticate_admin(identifier, password)
                if isinstance(identifier, str) and identifier.strip() and isinstance(password, str)
                else None
            )
        elif role == "teacher" and allow_teacher:
            actor = self.authenticate_teacher(pin)
        else:
            actor = None

        if actor is None:
            with self._registration_auth_lock:
                attempts, blocked_until = self._registration_auth_failures.get(attempt_key, (0, 0))
                attempts = attempts + 1 if blocked_until <= now else attempts
                blocked_until = now + 60 if attempts >= 5 else 0
                self._registration_auth_failures[attempt_key] = (attempts, blocked_until)
            if blocked_until:
                return False, "Too many incorrect attempts. Try again in a minute.", None, 429
            return False, "Teacher PIN or administrator credentials are incorrect", None, 401

        with self._registration_auth_lock:
            self._registration_auth_failures.pop(attempt_key, None)

        return True, "Authorization confirmed", {"role": role, **actor}, 200

    def authorize_registration(self, action, credentials, target_class=None, target_section=None, source=None):
        """Verify registration credentials and enforce the actor's database permissions."""
        if action not in {"add_student", "add_teacher", "remove_student"}:
            return False, "Invalid registration action", None, 400
        authorized, message, actor, status = self._verify_staff_credentials(
            action, credentials, allow_teacher=(action != "add_teacher"), source=source
        )
        if not authorized:
            return False, message, None, status

        if (actor["role"] == "teacher" and action == "add_student" and
                (target_class or target_section) and (actor["class"] or actor["section"])):
            class_matches = str(target_class or "").strip().casefold() == actor["class"].casefold()
            section_matches = str(target_section or "").strip().casefold() == actor["section"].casefold()
            if not class_matches or not section_matches:
                return False, "Teachers may register students only in their assigned class", None, 403

        return True, "Authorization confirmed", actor, 200

    def authorize_staff_action(self, action, credentials, source=None):
        """Verify teacher PIN or administrator password for manual attendance changes."""
        if action not in {"manual_student_attendance", "manual_teacher_attendance"}:
            return False, "Invalid authorization action", None, 400
        return self._verify_staff_credentials(
            action, credentials, allow_teacher=True, source=source
        )

    def get_admin_profile(self, admin_id):
        try:
            with self.connect() as conn:
                row = conn.execute(
                    "SELECT id, name, email, phone FROM administrators WHERE id = ?",
                    (admin_id,),
                ).fetchone()
            return {"id": str(row["id"]), "name": row["name"], "email": row["email"], "phone": row["phone"]} if row else None
        except sqlite3.Error as error:
            logger.error(f"Administrator profile error: {error}")
            return None

    def update_admin(self, admin_id, data):
        if not isinstance(data, dict):
            return False, "Invalid administrator details"
        name, email, phone = data.get("name"), data.get("email"), data.get("phone")
        if not isinstance(name, str) or not name.strip():
            return False, "Name is required"
        if not self._valid_email(email):
            return False, "Enter a valid email address"
        if not isinstance(phone, str) or not re.fullmatch(r"\d{10}", phone.strip()):
            return False, "Phone number must be exactly 10 digits"
        current_password = data.get("current_password")
        if not self.verify_user_password("admin", admin_id, current_password):
            return False, "Current password is incorrect"
        new_password = data.get("password", "")
        if new_password and not self._valid_password(new_password):
            return False, "New password must be 8 to 128 characters"
        if data.get("confirm_password", new_password) != new_password:
            return False, "Passwords do not match"
        try:
            with self.connect() as conn:
                other_admin = conn.execute("""
                    SELECT 1 FROM administrators
                    WHERE email = ? COLLATE NOCASE AND id != ?
                """, (email.strip(), admin_id)).fetchone()
                teacher = conn.execute(
                    "SELECT 1 FROM teachers WHERE email = ? COLLATE NOCASE",
                    (email.strip(),),
                ).fetchone()
                if other_admin or teacher:
                    return False, "Email is already registered"
                conn.execute("""
                    UPDATE administrators SET name = ?, email = ?, phone = ?
                    WHERE id = ?
                """, (name.strip(), email.strip().lower(), phone.strip(), admin_id))
                if new_password:
                    salt, digest = self._new_secret_hash(new_password)
                    conn.execute("""
                        UPDATE administrators SET password_salt = ?, password_hash = ?
                        WHERE id = ?
                    """, (salt, digest, admin_id))
            return True, "Administrator settings updated"
        except sqlite3.IntegrityError:
            return False, "Email is already registered"
        except sqlite3.Error as error:
            logger.error(f"Administrator update error: {error}")
            return False, "Database error"

    def get_user_profile(self, role, principal_id):
        if role == "admin":
            return self.get_admin_profile(principal_id)
        if role == "teacher":
            return self.get_teacher_profile(principal_id)
        return None

    def teacher_can_access_student(self, teacher_id, roll_number):
        try:
            with self.connect() as conn:
                row = conn.execute("""
                    SELECT 1 FROM students s JOIN teachers t
                      ON UPPER(t.assigned_class) = UPPER(s.class)
                     AND UPPER(t.assigned_section) = UPPER(s.section)
                    WHERE t.teacher_id = ? AND s.roll_number = ?
                """, (teacher_id, roll_number)).fetchone()
            return row is not None
        except sqlite3.Error as error:
            logger.error(f"Teacher student scope check error: {error}")
            return False

    def verify_user_password(self, role, principal_id, password):
        if not isinstance(password, str):
            return False
        queries = {
            "admin": ("SELECT password_salt, password_hash FROM administrators WHERE id = ?", principal_id),
            "teacher": ("SELECT password_salt, password_hash FROM teachers WHERE teacher_id = ?", principal_id),
        }
        if role not in queries:
            return False
        query, value = queries[role]
        try:
            with self.connect() as conn:
                row = conn.execute(query, (value,)).fetchone()
            return bool(row) and self._matches_secret(password, row["password_salt"], row["password_hash"])
        except sqlite3.Error as error:
            logger.error(f"Credential check error: {error}")
            return False

    # --------------------------------------------------
    # REGISTRATION AND DIRECTORY MANAGEMENT
    # --------------------------------------------------

    def add_student(self, data: dict) -> tuple[bool, str]:
        if not isinstance(data, dict):
            return False, "Invalid student data"
        required_fields = ("name", "roll_number")
        for field in required_fields:
            value = data.get(field)
            if not isinstance(value, str) or not value.strip():
                return False, f"Invalid or missing field: {field}"
        embedding = data.get("embedding")
        if not isinstance(embedding, list) or len(embedding) != 512:
            return False, "Invalid FaceNet512 embedding"
        try:
            embedding = [float(value) for value in embedding]
        except (ValueError, TypeError):
            return False, "Embedding contains invalid values"
        if not all(__import__("math").isfinite(value) for value in embedding):
            return False, "Embedding contains non-finite values"

        values = {}
        for field in STUDENT_FIELDS:
            value = data.get(field, "")
            if not isinstance(value, str):
                return False, f"Invalid field: {field}"
            values[field] = value.strip()
        values["stream"] = values["stream"].upper()
        values["section"] = values["section"].upper()
        if values["stream"] and values["stream"] not in {"PCM", "PCB", "COMMERCE", "HUMANITIES"}:
            return False, "Invalid stream"
        if values["date_of_birth"]:
            try:
                date.fromisoformat(values["date_of_birth"])
            except ValueError:
                return False, "Date of birth must be a valid date"

        try:
            with self.connect() as conn:
                conn.execute("""
                    INSERT INTO students (
                        name, father_name, mother_name, date_of_birth, roll_number,
                        class, section, stream, optional_sub, optional_sub_2, language_lit,
                        embedding
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    values["name"], values["father_name"], values["mother_name"],
                    values["date_of_birth"], values["roll_number"], values["class"],
                    values["section"], values["stream"], values["optional_sub"],
                    values["optional_sub_2"], values["language_lit"], json.dumps(embedding),
                ))
            logger.info("Student registration completed")
            return True, "Student registered successfully"
        except sqlite3.IntegrityError:
            return False, "Roll number already exists"
        except sqlite3.Error as error:
            logger.error(f"Student registration error: {error}")
            return False, "Database error"

    def add_teacher(self, data: dict) -> tuple[bool, str]:
        if not isinstance(data, dict):
            return False, "Invalid teacher data"
        import uuid

        teacher_id = uuid.uuid4().hex
        name = data.get("name")
        email = data.get("email")
        phone = data.get("phone")
        subject = data.get("subject", "")
        pin = data.get("pin")
        embedding = data.get("embedding")
        if not isinstance(name, str) or not name.strip():
            return False, "Teacher name is required"
        if not self._valid_email(email):
            return False, "Enter a valid teacher email address"
        if not isinstance(phone, str) or not re.fullmatch(r"\d{10}", phone.strip()):
            return False, "Phone number must be exactly 10 digits"
        if not isinstance(subject, str):
            return False, "Invalid subject"
        if not isinstance(pin, str) or not re.fullmatch(r"\d{4}", pin):
            return False, "Teacher PIN must be exactly 4 digits"
        if not isinstance(embedding, list) or len(embedding) != 512:
            return False, "Invalid FaceNet512 embedding"
        try:
            embedding = [float(value) for value in embedding]
            if not all(__import__("math").isfinite(value) for value in embedding):
                return False, "Embedding contains non-finite values"
        except (TypeError, ValueError):
            return False, "Embedding contains invalid values"

        pin_salt, pin_hash = self._new_secret_hash(pin)
        try:
            with self.connect() as conn:
                conn.execute("BEGIN IMMEDIATE")
                if self._email_exists(conn, email):
                    return False, "Email is already registered"
                for row in conn.execute("SELECT pin_salt, pin_hash FROM teachers WHERE pin_hash IS NOT NULL"):
                    if self._matches_secret(pin, row["pin_salt"], row["pin_hash"]):
                        return False, "Teacher PIN is already in use"
                conn.execute("""
                    INSERT INTO teachers (
                        teacher_id, name, subject, phone, email, assigned_class,
                        assigned_section, password_salt, password_hash,
                        pin_salt, pin_hash, embedding
                    ) VALUES (?, ?, ?, ?, ?, '', '', NULL, NULL, ?, ?, ?)
                """, (
                    teacher_id, name.strip(), subject.strip(), phone.strip(),
                    email.strip().lower(), pin_salt, pin_hash, json.dumps(embedding),
                ))
            data["teacher_id"] = teacher_id
            logger.info("Teacher registration completed with PIN authentication")
            return True, "Teacher registered successfully"
        except sqlite3.IntegrityError as error:
            logger.warning(f"Teacher registration conflict: {error}")
            return False, "Teacher registration could not be completed"
        except sqlite3.Error as error:
            logger.error(f"Teacher registration error: {error}")
            return False, "Database error"

    def delete_student(self, roll_number: str) -> tuple[bool, str]:
        """Delete a student and attendance linked to their database row."""
        if not isinstance(roll_number, str) or not roll_number.strip():
            return False, "Student roll number is required"
        try:
            with self.connect() as conn:
                student = conn.execute(
                    "SELECT id FROM students WHERE roll_number = ?", (roll_number.strip(),)
                ).fetchone()
                if student is None:
                    return False, "Student not found"
                conn.execute("DELETE FROM attendance WHERE student_id = ?", (student["id"],))
                conn.execute("DELETE FROM students WHERE id = ?", (student["id"],))
            logger.info("Student and linked attendance removed")
            return True, "Student removed successfully"
        except sqlite3.Error as error:
            logger.error(f"Student removal error: {error}")
            return False, "Database error"

    def get_all_student_attendance(self, attendance_date: str):
        try:
            attendance_date = date.fromisoformat(attendance_date).isoformat()
            with self.connect() as conn:
                rows = conn.execute("""
                    SELECT s.roll_number, s.name, s.class, s.section,
                           a.status, a.timestamp, a.source, a.marked_by
                    FROM students AS s LEFT JOIN attendance AS a
                      ON a.student_id = s.id AND a.attendance_date = ?
                    ORDER BY s.name COLLATE NOCASE
                """, (attendance_date,)).fetchall()
            return [{
                "person_id": row["roll_number"], "roll_number": row["roll_number"],
                "name": row["name"], "class": row["class"], "section": row["section"],
                "status": row["status"] or "not_marked",
                "timestamp": row["timestamp"],
                "source": row["source"] or "",
                "marked_by": row["marked_by"] or "",
            } for row in rows]
        except (sqlite3.Error, ValueError, TypeError) as error:
            logger.error(f"Student attendance retrieval error: {error}")
            return None

    def set_student_attendance(
        self, roll_number: str, attendance_date: str, status: str, marked_by: str = ""
    ):
        if status not in {"present", "absent"}:
            return False, "Status must be present or absent"
        if not isinstance(roll_number, str) or not roll_number.strip():
            return False, "Student roll number is required"
        try:
            attendance_date = date.fromisoformat(attendance_date).isoformat()
            timestamp = datetime.now().astimezone().isoformat()
            with self.connect() as conn:
                student = conn.execute(
                    "SELECT id FROM students WHERE roll_number = ?", (roll_number.strip(),)
                ).fetchone()
                if student is None:
                    return False, "Student not found"
                conn.execute("""
                    INSERT INTO attendance (student_id, attendance_date, timestamp, status, source, marked_by)
                    VALUES (?, ?, ?, ?, 'manual', ?)
                    ON CONFLICT(student_id, attendance_date) DO UPDATE SET
                      timestamp = excluded.timestamp,
                      status = excluded.status,
                      source = 'manual',
                      marked_by = excluded.marked_by
                """, (student["id"], attendance_date, timestamp, status, str(marked_by or "").strip()))
            logger.info(f"Student attendance status updated: status={status} date={attendance_date}")
            return True, "Attendance updated"
        except (sqlite3.Error, ValueError, TypeError) as error:
            logger.error(f"Attendance correction error: {error}")
            return False, "Could not update attendance"

    def get_all_teacher_presence(self, attendance_date: str):
        """Return attendance status for all registered teachers on the given date."""
        try:
            attendance_date = date.fromisoformat(attendance_date).isoformat()
            with self.connect() as conn:
                rows = conn.execute("""
                    SELECT t.teacher_id, t.name, t.subject, t.email, t.phone,
                           a.status, a.timestamp, a.source, a.marked_by
                    FROM teachers AS t
                    LEFT JOIN teacher_attendance AS a
                      ON a.teacher_id = t.id AND a.attendance_date = ?
                    ORDER BY t.name COLLATE NOCASE
                """, (attendance_date,)).fetchall()
            return [{
                "teacher_id": row["teacher_id"],
                "person_id": row["teacher_id"],
                "name": row["name"],
                "subject": row["subject"],
                "email": row["email"],
                "phone": row["phone"],
                "status": row["status"] or "not_marked",
                "timestamp": row["timestamp"],
                "source": row["source"] or "",
                "marked_by": row["marked_by"] or "",
            } for row in rows]
        except (sqlite3.Error, ValueError, TypeError) as error:
            logger.error(f"Teacher presence retrieval error: {error}")
            return None

    def set_teacher_presence(
        self, teacher_id: str, attendance_date: str, status: str, marked_by: str = ""
    ):
        """Mark a teacher Present or Absent in the independent teacher_attendance table."""
        if status not in {"present", "absent"}:
            return False, "Status must be present or absent"
        if not isinstance(teacher_id, str) or not teacher_id.strip():
            return False, "Teacher ID is required"
        try:
            attendance_date = date.fromisoformat(attendance_date).isoformat()
            timestamp = datetime.now().astimezone().isoformat()
            with self.connect() as conn:
                teacher = conn.execute(
                    "SELECT id FROM teachers WHERE teacher_id = ?", (teacher_id.strip(),)
                ).fetchone()
                if teacher is None:
                    return False, "Teacher not found"
                conn.execute("""
                    INSERT INTO teacher_attendance (teacher_id, attendance_date, timestamp, status, source, marked_by)
                    VALUES (?, ?, ?, ?, 'manual', ?)
                    ON CONFLICT(teacher_id, attendance_date) DO UPDATE SET
                      timestamp = excluded.timestamp,
                      status = excluded.status,
                      source = 'manual',
                      marked_by = excluded.marked_by
                """, (teacher["id"], attendance_date, timestamp, status, str(marked_by or "").strip()))
            logger.info(f"Teacher attendance status updated: status={status} date={attendance_date}")
            return True, "Teacher attendance updated"
        except (sqlite3.Error, ValueError, TypeError) as error:
            logger.error(f"Teacher attendance update error: {error}")
            return False, "Could not update teacher attendance"

    def get_teacher_profile(self, teacher_id: str):
        try:
            with self.connect() as conn:
                row = conn.execute("""
                    SELECT teacher_id, name, email, phone, subject, assigned_class, assigned_section
                    FROM teachers WHERE teacher_id = ?
                """, (teacher_id,)).fetchone()
            if not row:
                return None
            return {
                "id": row["teacher_id"], "teacher_id": row["teacher_id"],
                "name": row["name"], "email": row["email"], "phone": row["phone"],
                "subject": row["subject"], "class": row["assigned_class"],
                "section": row["assigned_section"],
            }
        except sqlite3.Error as error:
            logger.error(f"Teacher profile retrieval error: {error}")
            return None

    def get_student_profile(self, roll_number: str):
        try:
            with self.connect() as conn:
                row = conn.execute("""
                    SELECT name, father_name, mother_name, date_of_birth,
                           roll_number, class, section, stream, optional_sub, optional_sub_2, language_lit
                    FROM students WHERE roll_number = ?
                """, (roll_number,)).fetchone()
            return dict(row) if row else None
        except sqlite3.Error as error:
            logger.error(f"Student profile retrieval error: {error}")
            return None

    def list_students(self, teacher_id=None):
        try:
            with self.connect() as conn:
                if teacher_id:
                    teacher = conn.execute(
                        "SELECT 1 FROM teachers WHERE teacher_id = ?", (teacher_id,)
                    ).fetchone()
                    if teacher is None:
                        return None
                rows = conn.execute("""
                    SELECT name, father_name, mother_name, date_of_birth, roll_number,
                           class, section, stream, optional_sub, optional_sub_2, language_lit
                    FROM students ORDER BY name COLLATE NOCASE
                """).fetchall()
            return [dict(row) for row in rows]
        except sqlite3.Error as error:
            logger.error(f"Student list error: {error}")
            return None

    def list_teachers(self):
        try:
            with self.connect() as conn:
                rows = conn.execute("""
                    SELECT teacher_id, name, email, phone, subject,
                           assigned_class AS class, assigned_section AS section
                    FROM teachers ORDER BY name COLLATE NOCASE
                """).fetchall()
            return [dict(row) for row in rows]
        except sqlite3.Error as error:
            logger.error(f"Teacher list error: {error}")
            return None

    def update_student(self, roll_number, data):
        if not isinstance(data, dict):
            return False, "Invalid student data"
        fields = ("name", "father_name", "mother_name", "date_of_birth", "class", "section", "stream", "optional_sub", "optional_sub_2", "language_lit")
        values = {}
        for field in fields:
            value = data.get(field, "")
            if not isinstance(value, str):
                return False, f"Invalid field: {field}"
            values[field] = value.strip()
        if any(not values[field] for field in fields[:7]):
            return False, "Complete the required student fields"
        if values["stream"].upper() not in {"PCM", "PCB", "COMMERCE", "HUMANITIES"}:
            return False, "Invalid stream"
        try:
            date.fromisoformat(values["date_of_birth"])
        except ValueError:
            return False, "Date of birth must be a valid date"
        values["section"] = values["section"].upper()
        values["stream"] = values["stream"].upper()
        try:
            with self.connect() as conn:
                assignments = ", ".join(f"{field} = ?" for field in fields)
                params = [values[field] for field in fields]
                params.append(roll_number)
                cursor = conn.execute(f"UPDATE students SET {assignments} WHERE roll_number = ?", params)
                if not cursor.rowcount:
                    return False, "Student not found"
            return True, "Student updated"
        except sqlite3.Error as error:
            logger.error(f"Student update error: {error}")
            return False, "Database error"

    def update_teacher(self, teacher_id, data):
        if not isinstance(data, dict):
            return False, "Invalid teacher data"
        name = data.get("name")
        subject = data.get("subject", "")
        phone = data.get("phone")
        email = data.get("email")
        new_pin = data.get("pin", "")
        if not isinstance(name, str) or not name.strip():
            return False, "Teacher name is required"
        if not isinstance(subject, str):
            return False, "Invalid subject"
        if not isinstance(phone, str) or not re.fullmatch(r"\d{10}", phone.strip()):
            return False, "Phone number must be exactly 10 digits"
        if not self._valid_email(email):
            return False, "Enter a valid email address"
        if new_pin and (not isinstance(new_pin, str) or not re.fullmatch(r"\d{4}", new_pin)):
            return False, "New Teacher PIN must be exactly 4 digits"
        try:
            with self.connect() as conn:
                conn.execute("BEGIN IMMEDIATE")
                if self._email_exists(conn, email, teacher_id):
                    return False, "Email is already registered"
                if new_pin:
                    other_teachers = conn.execute("""
                        SELECT pin_salt, pin_hash FROM teachers
                        WHERE teacher_id != ? AND pin_hash IS NOT NULL
                    """, (teacher_id,)).fetchall()
                    if any(self._matches_secret(new_pin, row["pin_salt"], row["pin_hash"]) for row in other_teachers):
                        return False, "Teacher PIN is already in use"
                cursor = conn.execute("""
                    UPDATE teachers SET name = ?, subject = ?, phone = ?, email = ?
                    WHERE teacher_id = ?
                """, (
                    name.strip(), subject.strip(), phone.strip(), email.strip().lower(), teacher_id,
                ))
                if not cursor.rowcount:
                    return False, "Teacher not found"
                if new_pin:
                    salt, digest = self._new_secret_hash(new_pin)
                    conn.execute("""
                        UPDATE teachers SET pin_salt = ?, pin_hash = ?
                        WHERE teacher_id = ?
                    """, (salt, digest, teacher_id))
            logger.info("Teacher account details updated")
            return True, "Teacher updated"
        except sqlite3.IntegrityError as error:
            if "email" in str(error).lower():
                return False, "Email is already registered"
            if "pin" in str(error).lower():
                return False, "Teacher PIN is already in use"
            logger.error(f"Teacher update error: {error}")
            return False, "Database error"
        except sqlite3.Error as error:
            logger.error(f"Teacher update error: {error}")
            return False, "Database error"

    # --------------------------------------------------
    # GET STUDENT EMBEDDINGS
    # --------------------------------------------------

    def get_embeddings(self):

        try:
            with self.connect() as conn:
                rows = conn.execute("""
                    SELECT roll_number, name, embedding
                    FROM students
                """).fetchall()

            people = []

            for row in rows:
                if not row["embedding"]:
                    continue

                people.append({
                    "roll_number": row["roll_number"],
                    "person_id": row["roll_number"],
                    "name": row["name"],
                    "person_type": "student",
                    "embedding": json.loads(row["embedding"])
                })

            with self.connect() as conn:
                teacher_rows = conn.execute("""
                    SELECT teacher_id, name, embedding FROM teachers
                """).fetchall()

            for row in teacher_rows:
                if row["embedding"]:
                    people.append({
                        "roll_number": row["teacher_id"],
                        "person_id": row["teacher_id"],
                        "name": row["name"],
                        "person_type": "teacher",
                        "embedding": json.loads(row["embedding"])
                    })

            return people

        except (sqlite3.Error, ValueError, TypeError) as error:
            logger.error(f"Embedding retrieval error: {error}")
            return None

    # --------------------------------------------------
    # ATTENDANCE
    # --------------------------------------------------

    def mark_attendance(self, person_id: str, person_type: str = "student", overwrite_absent: bool = False):

        if person_type not in {"student", "teacher"}:
            return False, "Invalid person type"
        if not isinstance(person_id, str) or not person_id.strip():
            return False, "Invalid person ID"

        now = datetime.now().astimezone()

        attendance_date = now.date().isoformat()
        timestamp = now.isoformat()

        try:
            with self.connect() as conn:

                if person_type == "student":
                    person = conn.execute("""
                        SELECT id FROM students WHERE roll_number = ?
                    """, (person_id.strip(),)).fetchone()
                    table, column = "attendance", "student_id"
                    log_label = "Student"
                else:
                    person = conn.execute("""
                        SELECT id FROM teachers WHERE teacher_id = ?
                    """, (person_id.strip(),)).fetchone()
                    table, column = "teacher_attendance", "teacher_id"
                    log_label = "Teacher"

                if person is None:
                    return False, f"{log_label} not found"

                # Table and column names are selected only from the fixed
                # student/teacher branches above; request values stay bound.
                if overwrite_absent:
                    cursor = conn.execute(
                        f"INSERT INTO {table} ({column}, attendance_date, timestamp, status, source, marked_by) "
                        "VALUES (?, ?, ?, 'present', 'auto', 'Camera') "
                        f"ON CONFLICT({column}, attendance_date) DO UPDATE SET "
                        "timestamp = excluded.timestamp, "
                        "status = 'present', "
                        "source = 'auto', "
                        "marked_by = 'Camera' "
                        f"WHERE {table}.status != 'present'",
                        (person["id"], attendance_date, timestamp),
                    )
                else:
                    cursor = conn.execute(
                        f"INSERT OR IGNORE INTO {table} ({column}, attendance_date, timestamp, status, source, marked_by) "
                        "VALUES (?, ?, ?, 'present', 'auto', 'Camera')",
                        (person["id"], attendance_date, timestamp),
                    )

                if cursor.rowcount == 0:
                    return True, "Attendance already recorded"

            logger.info(f"{log_label} attendance marked")

            return True, "Attendance recorded successfully"

        except sqlite3.Error as error:
            logger.error(f"Attendance error: {error}")
            return False, "Database error"

    def get_student_today_status(self, roll_number: str, attendance_date: str | None = None):
        target_date = attendance_date or datetime.now().astimezone().date().isoformat()
        try:
            target_date = date.fromisoformat(target_date).isoformat()
            with self.connect() as conn:
                row = conn.execute("""
                    SELECT s.roll_number, s.name, a.status, a.timestamp, a.source
                    FROM students AS s
                    LEFT JOIN attendance AS a
                      ON a.student_id = s.id AND a.attendance_date = ?
                    WHERE s.roll_number = ?
                """, (target_date, roll_number.strip())).fetchone()
            if row is None:
                return None
            return {
                "roll_number": row["roll_number"],
                "name": row["name"],
                "date": target_date,
                "status": row["status"] or "not_marked",
                "timestamp": row["timestamp"],
                "source": row["source"] or "",
            }
        except (sqlite3.Error, ValueError, TypeError) as error:
            logger.error(f"Single student attendance lookup error: {error}")
            return None

    @staticmethod
    def _summarize_records(records: list[dict], attendance_date: str) -> dict:
        total = len(records)
        present = sum(1 for item in records if item.get("status") == "present")
        absent = sum(1 for item in records if item.get("status") == "absent")
        not_marked = max(total - present - absent, 0)
        present_pct = round((present / total) * 100) if total else 0
        return {
            "date": attendance_date,
            "total": total,
            "present": present,
            "absent": absent,
            "not_marked": not_marked,
            "present_pct": present_pct,
        }

    def get_attendance_summary(self, scope: str = "student", attendance_date: str | None = None):
        target_date = attendance_date or datetime.now().astimezone().date().isoformat()
        try:
            target_date = date.fromisoformat(target_date).isoformat()
        except (ValueError, TypeError):
            return None
        if scope == "teacher":
            records = self.get_all_teacher_presence(target_date)
        elif scope == "student":
            records = self.get_all_student_attendance(target_date)
        else:
            return None
        if records is None:
            return None
        return self._summarize_records(records, target_date)

    def get_teacher_presence_history(self, teacher_id: str):
        try:
            with self.connect() as conn:
                rows = conn.execute("""
                    SELECT attendance_date AS date, status, timestamp, source, marked_by
                    FROM teacher_attendance
                    WHERE teacher_id = (SELECT id FROM teachers WHERE teacher_id = ?)
                    ORDER BY attendance_date DESC
                """, (teacher_id,)).fetchall()
            return [dict(row) for row in rows]
        except sqlite3.Error as error:
            logger.error(f"Teacher attendance history error: {error}")
            return None

    def get_attendance_analytics(self, scope: str = "student"):
        """Return daily and per-person attendance analytics without mixing students and teachers."""
        if scope not in {"student", "teacher"}:
            return None
        try:
            with self.connect() as conn:
                if scope == "student":
                    total_enrolled = conn.execute("SELECT COUNT(*) FROM students").fetchone()[0]
                    daily_rows = conn.execute("""
                        SELECT attendance_date AS date,
                               SUM(CASE WHEN status = 'present' THEN 1 ELSE 0 END) AS present_count,
                               SUM(CASE WHEN status = 'absent' THEN 1 ELSE 0 END) AS absent_count,
                               COUNT(*) AS recorded_count
                        FROM attendance
                        GROUP BY attendance_date
                        ORDER BY attendance_date DESC
                        LIMIT 30
                    """).fetchall()
                    person_rows = conn.execute("""
                        SELECT s.roll_number AS person_id,
                               s.name,
                               s.class || CASE WHEN s.section != '' THEN ' · ' || s.section ELSE '' END AS subtitle,
                               SUM(CASE WHEN a.status = 'present' THEN 1 ELSE 0 END) AS present_days,
                               SUM(CASE WHEN a.status = 'absent' THEN 1 ELSE 0 END) AS absent_days,
                               COUNT(a.id) AS total_recorded,
                               MAX(a.attendance_date) AS latest_date
                        FROM students AS s
                        LEFT JOIN attendance AS a ON a.student_id = s.id
                        GROUP BY s.id
                        ORDER BY s.name COLLATE NOCASE
                    """).fetchall()
                else:
                    total_enrolled = conn.execute("SELECT COUNT(*) FROM teachers").fetchone()[0]
                    daily_rows = conn.execute("""
                        SELECT attendance_date AS date,
                               SUM(CASE WHEN status = 'present' THEN 1 ELSE 0 END) AS present_count,
                               SUM(CASE WHEN status = 'absent' THEN 1 ELSE 0 END) AS absent_count,
                               COUNT(*) AS recorded_count
                        FROM teacher_attendance
                        GROUP BY attendance_date
                        ORDER BY attendance_date DESC
                        LIMIT 30
                    """).fetchall()
                    person_rows = conn.execute("""
                        SELECT t.teacher_id AS person_id,
                               t.name,
                               COALESCE(NULLIF(t.subject, ''), t.email) AS subtitle,
                               SUM(CASE WHEN a.status = 'present' THEN 1 ELSE 0 END) AS present_days,
                               SUM(CASE WHEN a.status = 'absent' THEN 1 ELSE 0 END) AS absent_days,
                               COUNT(a.id) AS total_recorded,
                               MAX(a.attendance_date) AS latest_date
                        FROM teachers AS t
                        LEFT JOIN teacher_attendance AS a ON a.teacher_id = t.id
                        GROUP BY t.id
                        ORDER BY t.name COLLATE NOCASE
                    """).fetchall()

            daily = []
            total_present = 0
            total_absent = 0
            for row in daily_rows:
                p = int(row["present_count"] or 0)
                a = int(row["absent_count"] or 0)
                r = int(row["recorded_count"] or 0)
                total_present += p
                total_absent += a
                denom = total_enrolled or r
                daily.append({
                    "date": row["date"],
                    "present": p,
                    "absent": a,
                    "recorded": r,
                    "present_pct": round((p / denom) * 100) if denom else 0,
                })

            people = []
            for row in person_rows:
                p = int(row["present_days"] or 0)
                a = int(row["absent_days"] or 0)
                rec = int(row["total_recorded"] or 0)
                people.append({
                    "person_id": row["person_id"],
                    "name": row["name"],
                    "subtitle": row["subtitle"] or "",
                    "present_days": p,
                    "absent_days": a,
                    "total_recorded": rec,
                    "attendance_pct": round((p / rec) * 100) if rec else 0,
                    "latest_date": row["latest_date"],
                })

            total_records = total_present + total_absent
            return {
                "scope": scope,
                "total_enrolled": total_enrolled,
                "total_sessions": len(daily),
                "total_present": total_present,
                "total_absent": total_absent,
                "overall_present_pct": round((total_present / total_records) * 100) if total_records else 0,
                "daily": daily,
                "people": people,
            }
        except sqlite3.Error as error:
            logger.error(f"Attendance analytics error ({scope}): {error}")
            return None

    def get_class_options(self, teacher_id=None):
        try:
            with self.connect() as conn:
                if teacher_id:
                    teacher = conn.execute("""
                        SELECT assigned_class AS class, assigned_section AS section
                        FROM teachers WHERE teacher_id = ?
                    """, (teacher_id,)).fetchone()
                    if teacher is None:
                        return None
                    return [dict(teacher)]
                rows = conn.execute("""
                    SELECT DISTINCT class, section FROM students
                    ORDER BY class, section COLLATE NOCASE
                """).fetchall()
            return [dict(row) for row in rows]
        except sqlite3.Error as error:
            logger.error(f"Class list error: {error}")
            return None

    def get_class_attendance(self, class_name, section, attendance_date):
        try:
            attendance_date = date.fromisoformat(attendance_date).isoformat()
            with self.connect() as conn:
                rows = conn.execute("""
                    SELECT s.roll_number, s.name, s.class, s.section,
                           a.status, a.timestamp
                    FROM students AS s
                    LEFT JOIN attendance AS a
                      ON a.student_id = s.id AND a.attendance_date = ?
                    WHERE UPPER(s.class) = UPPER(?) AND UPPER(s.section) = UPPER(?)
                    ORDER BY CAST(s.roll_number AS INTEGER), s.name COLLATE NOCASE
                """, (attendance_date, class_name, section)).fetchall()
            return [{
                "person_id": row["roll_number"],
                "roll_number": row["roll_number"],
                "name": row["name"],
                "class": row["class"],
                "section": row["section"],
                "status": row["status"] or "not_marked",
                "timestamp": row["timestamp"],
            } for row in rows]
        except (sqlite3.Error, ValueError, TypeError) as error:
            logger.error(f"Class attendance retrieval error: {error}")
            return None

    def get_teacher_attendance(self, teacher_id: str, attendance_date: str):
        try:
            options = self.get_class_options(teacher_id)
            if not options:
                return None
            return self.get_class_attendance(
                options[0]["class"], options[0]["section"], attendance_date
            )
        except (KeyError, TypeError):
            return None

    def get_student_attendance(self, roll_number: str):
        try:
            with self.connect() as conn:
                rows = conn.execute("""
                    SELECT attendance_date AS date, status, timestamp
                    FROM attendance
                    WHERE student_id = (SELECT id FROM students WHERE roll_number = ?)
                    ORDER BY attendance_date DESC
                """, (roll_number,)).fetchall()
            return [dict(row) for row in rows]
        except sqlite3.Error as error:
            logger.error(f"Student attendance history error: {error}")
            return None

    def set_teacher_attendance(
        self, teacher_id: str, student_roll: str, attendance_date: str, status: str
    ) -> tuple[bool, str]:
        options = self.get_class_options(teacher_id)
        if not options:
            return False, "Teacher not found"
        return self.set_class_attendance(
            options[0]["class"], options[0]["section"], student_roll,
            attendance_date, status, teacher_id=teacher_id,
        )

    def set_class_attendance(
        self, class_name: str, section: str, student_roll: str,
        attendance_date: str, status: str, teacher_id=None
    ) -> tuple[bool, str]:
        if not isinstance(status, str) or status not in {"present", "absent"}:
            return False, "Status must be present or absent"
        if not isinstance(student_roll, str) or not student_roll.strip():
            return False, "Student roll number is required"
        try:
            attendance_date = date.fromisoformat(attendance_date).isoformat()
            timestamp = datetime.now().astimezone().isoformat()
            with self.connect() as conn:
                if teacher_id:
                    student = conn.execute("""
                        SELECT s.id
                        FROM students AS s
                        JOIN teachers AS t
                          ON UPPER(t.assigned_class) = UPPER(s.class)
                         AND UPPER(t.assigned_section) = UPPER(s.section)
                        WHERE t.teacher_id = ? AND s.roll_number = ?
                    """, (teacher_id, student_roll.strip())).fetchone()
                else:
                    student = conn.execute("""
                        SELECT id FROM students
                        WHERE roll_number = ? AND UPPER(class) = UPPER(?)
                          AND UPPER(section) = UPPER(?)
                    """, (student_roll.strip(), class_name, section)).fetchone()
                if student is None:
                    return False, "Student is not in the selected class"

                conn.execute("""
                    INSERT INTO attendance (student_id, attendance_date, timestamp, status)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(student_id, attendance_date)
                    DO UPDATE SET timestamp = excluded.timestamp, status = excluded.status
                """, (student["id"], attendance_date, timestamp, status))
            return True, "Attendance updated"
        except (sqlite3.Error, ValueError, TypeError) as error:
            logger.error(f"Attendance correction error: {error}")
            return False, "Could not update attendance"

    def get_today_attendance(self):
        today = datetime.now().astimezone().date().isoformat()
        try:
            with self.connect() as conn:
                student_rows = conn.execute("""
                    SELECT s.roll_number, s.name, a.timestamp, a.status
                    FROM students AS s
                    LEFT JOIN attendance AS a
                      ON a.student_id = s.id AND a.attendance_date = ?
                    ORDER BY s.name COLLATE NOCASE
                """, (today,)).fetchall()
                teacher_rows = conn.execute("""
                    SELECT t.teacher_id AS person_id, t.name, a.timestamp, a.status
                    FROM teachers AS t
                    LEFT JOIN teacher_attendance AS a
                      ON a.teacher_id = t.id AND a.attendance_date = ?
                    ORDER BY t.name COLLATE NOCASE
                """, (today,)).fetchall()
            records = [{
                "person_type": "student",
                "person_id": row["roll_number"],
                "roll_number": row["roll_number"],
                "name": row["name"],
                "present": row["status"] == "present",
                "status": row["status"] or "not_marked",
                "timestamp": row["timestamp"],
            } for row in student_rows]
            records.extend({
                "person_type": "teacher",
                "person_id": row["person_id"],
                "roll_number": row["person_id"],
                "name": row["name"],
                "present": row["status"] == "present",
                "status": row["status"] or "not_marked",
                "timestamp": row["timestamp"],
            } for row in teacher_rows)
            return records
        except sqlite3.Error as error:
            logger.error(f"Attendance list error: {error}")
            return None
