
import logging
import threading
import time
from datetime import datetime

import cv2
import numpy as np

from vision.recogination import referenceEmbedding, cosine_distance
from vision.network import Network

logger = logging.getLogger(__name__)



class Camera:
    def __init__(
        self,
        index: int = 0,
        aiScale: float = 0.5,
        threshold: float = 0.30,
        dbPath: str = "resources/database/mock.json",
    ):
        if aiScale <= 0:
            raise ValueError("aiScale must be greater than 0")

        self._index = index
        self._aiScale = aiScale
        self._threshold = threshold
        self._dbPath = dbPath
        self._camera = None

        self._running = False
        self._enrolling = False
        self._reload_db = False

        self._frame = None
        self._faces = []
        self._aiBusy = False
        self._last_logged_identification = None
        self._last_recognition_error = None

        self._lock = threading.Lock()
        self._recognition_lock = threading.Lock()
        self._captureThread = None
        self._aiThread = None

        self._network = Network()
        self._embeddings_loader = None
        self._attendance_handler = None

        self._attendance_recorded = set()
        self._attendance_pending = set()
        self._attendance_last_attempt = {}

        self._attendance_lock = threading.Lock()

    def set_local_backend(self, embeddings_loader=None, attendance_handler=None):
        """Register in-process database callbacks used when the standalone API server is absent."""
        self._embeddings_loader = embeddings_loader
        self._attendance_handler = attendance_handler

    def open(self) -> bool:
        if self._camera is not None:
            return True

        cam = cv2.VideoCapture(self._index)
        if not cam.isOpened():
            logger.error("Failed to open camera")
            cam.release()
            return False

        cam.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        cam.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        with self._lock:
            self._camera = cam
            self._running = True

        self._captureThread = threading.Thread(
            target=self._capture_loop,
            name="CameraCaptureThread",
            daemon=True,
        )
        self._aiThread = threading.Thread(
            target=self._ai_loop,
            name="DeepFaceThread",
            daemon=True,
        )

        self._captureThread.start()
        self._aiThread.start()

        logger.info("Camera opened successfully")
        return True

    def _capture_loop(self):
        while self._running:
            with self._lock:
                cam = self._camera
                enrolling = self._enrolling

            if cam is None:
                break

            if enrolling:
                time.sleep(0.02)
                continue

            ret, frame = cam.read()
            if not ret or frame is None:
                time.sleep(0.005)
                continue

            with self._lock:
                self._frame = frame

    def _match_face(
        self,
        live_emb: np.ndarray,
        known_db: dict
    ) -> tuple[str, float, tuple[str, str] | None]:

        if not known_db:
            return "Unknown", 1.0, None

        best_name = "Unknown"
        best_attendance = None
        best_dist = float("inf")

        for roll_number, student in known_db.items():

            dist = cosine_distance(
                live_emb,
                student["embedding"]
            )

            if dist < best_dist:
                best_dist = dist
                best_name = student["name"]
                best_attendance = (
                    student.get("person_type", "student"),
                    student.get("attendance_id", roll_number),
                )

        if best_dist < self._threshold:
            return best_name, best_dist, best_attendance

        return "Unknown", best_dist, None


    def _ai_loop(self):

        inv_scale = 1.0 / self._aiScale

        known_db = {}
        loaded = False

        while self._running:

            with self._lock:
                reload_requested = self._reload_db
                self._reload_db = False

                enrolling = self._enrolling

                frame = (
                    None if self._frame is None
                    else self._frame.copy()
                )

            # Download embeddings at startup or after registration
            if reload_requested or not loaded:

                students = self._network.get_embeddings()
                if students is None and self._embeddings_loader is not None:
                    students = self._embeddings_loader()

                if students is not None:

                    new_db = {}

                    for student in students:

                        try:
                            roll = student["roll_number"]
                            person_type = student.get("person_type", "student")
                            name = student["name"]

                            emb = np.asarray(
                                student["embedding"],
                                dtype=np.float32
                            )

                            if emb.shape != (512,):
                                logger.warning(
                                    "Invalid student embedding dimensions"
                                )
                                continue

                            new_db[f"{person_type}:{student.get('person_id', roll)}"] = {
                                "name": name,
                                "embedding": emb,
                                "person_type": person_type,
                                "attendance_id": roll,
                            }

                        except (KeyError, TypeError, ValueError) as error:
                            logger.warning(
                                f"Invalid student embedding record: {type(error).__name__}"
                            )

                    known_db = new_db
                    loaded = True

                    logger.info(
                        f"Downloaded {len(known_db)} student embeddings"
                    )

                else:
                    logger.warning(
                        "Could not download embeddings. Retrying..."
                    )

                    time.sleep(2)
                    continue

            if enrolling or frame is None:
                time.sleep(0.02)
                continue

            if self._aiScale != 1.0:

                smallFrame = cv2.resize(
                    frame,
                    (0, 0),
                    fx=self._aiScale,
                    fy=self._aiScale,
                    interpolation=cv2.INTER_LINEAR
                )

            else:
                smallFrame = frame

            with self._lock:
                self._aiBusy = True

            try:

                with self._recognition_lock:
                    live_faces = referenceEmbedding.getLiveEmbedding(
                        smallFrame
                    )

                matched_faces = []

                for x, y, w, h, emb in live_faces:

                    sx = int(x * inv_scale)
                    sy = int(y * inv_scale)
                    sw = int(w * inv_scale)
                    sh = int(h * inv_scale)

                    label, dist, attendance_target = self._match_face(
                        emb,
                        known_db
                    )

                    matched_faces.append((
                        sx, sy, sw, sh,
                        label, dist, attendance_target
                    ))

                    # Submit automatic student attendance asynchronously
                    if attendance_target is not None:
                        person_type, person_id = attendance_target
                        if person_type == "student":
                            self._schedule_attendance(person_type, person_id)

                with self._lock:

                    if not self._enrolling:
                        self._faces = matched_faces

                known_students = [
                    (face[2] * face[3], face[4], face[6][1]) for face in matched_faces
                    if face[4] != "Unknown" and face[6] and face[6][0] == "student"
                ]
                current_identity = (
                    max(known_students, key=lambda item: item[0])[1:]
                    if known_students else None
                )
                if current_identity != self._last_logged_identification:
                    if current_identity:
                        logger.info("Recognized an enrolled student")
                    elif self._last_logged_identification:
                        logger.info("No recognized student currently in camera view")
                    self._last_logged_identification = current_identity

                if self._last_recognition_error:
                    logger.info("Face recognition recovered")
                    self._last_recognition_error = None

            except Exception as error:
                with self._lock:
                    self._faces = []
                error_kind = type(error).__name__
                if error_kind != self._last_recognition_error:
                    logger.error(f"Face recognition failed: {error_kind}: {error}")
                    self._last_recognition_error = error_kind

                time.sleep(0.05)

            finally:

                with self._lock:
                    self._aiBusy = False

            time.sleep(0.01)

    def scan_face(self):
        """Capture one face embedding from the current camera frame."""
        with self._lock:
            if not self._running or self._frame is None:
                return False, "Camera is not ready yet"
            if self._enrolling:
                return False, "Another registration is in progress"
            self._enrolling = True
            snapshot = self._frame.copy()

        try:
            with self._recognition_lock:
                embedding = [
                    float(value)
                    for value in referenceEmbedding.getEmbeddingOfImage(snapshot)
                ]
            return True, embedding
        except Exception as error:
            logger.error(f"Face scan failed: {error}")
            return False, str(error)
        finally:
            with self._lock:
                self._enrolling = False

    def enroll_person(self, data, embedding):
        """Save person details together with an embedding from a prior scan."""
        if not isinstance(data, dict):
            return False, "Invalid registration details"
        if data.get("person_type") not in {"student", "teacher"}:
            return False, "Choose student or teacher"
        if not isinstance(embedding, list) or len(embedding) != 512:
            return False, "Scan the face before saving"

        person = dict(data)
        person["embedding"] = embedding
        status, response = self._network.register_person(person)
        if status == 201 and response and response.get("success"):
            with self._lock:
                self._reload_db = True
            return True, response.get("message", "Person registered")

        message = response.get("message") if response else None
        return False, message or "Registration request failed"

    def reload_embeddings(self):
        """Ask the recognition worker to load newly registered people."""
        with self._lock:
            self._reload_db = True
            self._faces = []


    def mark_attendance_cached(self, person_type, person_id, attendance_date=None):
        target_date = attendance_date or datetime.now().astimezone().date().isoformat()
        with self._attendance_lock:
            self._attendance_recorded.add((person_type, person_id, target_date))

    def clear_attendance_cache(self, person_type=None, person_id=None, attendance_date=None):
        target_date = attendance_date or datetime.now().astimezone().date().isoformat()
        with self._attendance_lock:
            if person_type is None or person_id is None:
                self._attendance_recorded.clear()
                self._attendance_last_attempt.clear()
            else:
                key = (person_type, person_id, target_date)
                self._attendance_recorded.discard(key)
                self._attendance_last_attempt.pop(key, None)

    def _schedule_attendance(self, person_type, person_id):

        now = time.monotonic()
        attendance_key = (
            person_type,
            person_id,
            datetime.now().astimezone().date().isoformat(),
        )

        with self._attendance_lock:

            if attendance_key in self._attendance_recorded:
                return

            if attendance_key in self._attendance_pending:
                return

            last_attempt = self._attendance_last_attempt.get(
                attendance_key, 0
            )

            # Retry failed requests after 5 seconds
            if now - last_attempt < 5:
                return

            self._attendance_pending.add(attendance_key)
            self._attendance_last_attempt[attendance_key] = now

        threading.Thread(
            target=self._send_attendance,
            args=(person_type, person_id, attendance_key),
            daemon=True
        ).start()


    def _send_attendance(self, person_type, person_id, attendance_key):

        try:

            status, response = self._network.send_attendance(person_type, person_id)

            if (
                status == 200
                and response is not None
                and response.get("success")
            ):

                with self._attendance_lock:
                    self._attendance_recorded.add(attendance_key)

                logger.info(
                    f"{person_type.title()} attendance submitted successfully"
                )
                return

            if self._attendance_handler is not None:
                ok, _msg = self._attendance_handler(person_type, person_id)
                if ok:
                    with self._attendance_lock:
                        self._attendance_recorded.add(attendance_key)
                    logger.info(
                        f"{person_type.title()} attendance recorded directly"
                    )
                    return

            logger.warning(
                f"{person_type.title()} attendance submission failed"
            )

        finally:

            with self._attendance_lock:
                self._attendance_pending.discard(attendance_key)

    def get_stream_frame(self):
        with self._lock:
            frame = None if self._frame is None else self._frame.copy()
            faces = list(self._faces)

        if frame is None:
            return None

        for x, y, w, h, label, _distance, _target in faces:
            known = label != "Unknown"
            color = (0, 255, 0) if known else (0, 165, 255)
            cv2.rectangle(frame, (x, y), (x + w, y + h), color, 2)
            display_label = label if known else "Unknown Person"
            cv2.putText(
                frame,
                display_label,
                (x, max(y - 8, 18)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                color,
                2,
            )

        encoded, buffer = cv2.imencode(".jpg", frame)
        return buffer.tobytes() if encoded else None

    def get_current_identification(self):
        """Return a student identity or an explicit unknown-person status."""
        with self._lock:
            known_students = [
                (w * h, label, target[1])
                for _x, _y, w, h, label, _distance, target in self._faces
                if label != "Unknown" and target and target[0] == "student"
            ]
            has_unknown_face = any(
                label == "Unknown" and target is None
                for _x, _y, _w, _h, label, _distance, target in self._faces
            )
        if not known_students:
            if has_unknown_face:
                return {
                    "status": "unknown",
                    "name": "Unknown Person",
                    "roll_number": None,
                }
            return None
        _area, name, roll_number = max(known_students, key=lambda item: item[0])
        return {"status": "known", "name": name, "roll_number": roll_number}



    def show(self):
        try:
            while self._running:
                with self._lock:
                    frame = None if self._frame is None else self._frame.copy()
                    faces = list(self._faces)

                if frame is None:
                    time.sleep(0.01)
                    continue
                
                for x, y, w, h, label, _dist, _target in faces:
                    color = (0, 255, 0) if label != "Unknown" else (0, 165, 255)
                    cv2.rectangle(
                        frame,
                        (x, y),
                        (x + w, y + h),
                        color,
                        2,
                    )

                cv2.imshow("Webcam Feed", frame)

                key = cv2.waitKey(1) & 0xFF
                if key == ord("q"):
                    break
        finally:
            self.close()

    def close(self):
        with self._lock:
            if not self._running and self._camera is None:
                return True
            self._running = False

        if self._captureThread is not None and self._captureThread.is_alive():
            self._captureThread.join(timeout=1.0)

        if self._aiThread is not None and self._aiThread.is_alive():
            self._aiThread.join(timeout=2.0)

        with self._lock:
            if self._camera is not None:
                self._camera.release()
                self._camera = None

        cv2.destroyAllWindows()
        logger.info("Camera closed successfully")
        return True


# camera variable is used for main.py
camera = Camera(aiScale=0.5)

