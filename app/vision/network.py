

import logging

import requests as req

from database.database import DataBaseSystem

logger = logging.getLogger(__name__)


LOCAL_HOST_URL = "http://127.0.0.1:5000"



class Network:

    def __init__(self, url: str = LOCAL_HOST_URL):
        self._url = url.rstrip("/")
        service_database = DataBaseSystem()
        service_database.init()
        self._service_token = service_database.get_service_token()

    def _headers(self):
        return {"X-ClassSync-Service": self._service_token} if self._service_token else {}

    def _post(self, endpoint, data, timeout=(1.5, 10)):

        try:
            response = req.post(
                self._url + endpoint,
                json=data,
                headers=self._headers(),
                timeout=timeout
            )

            try:
                result = response.json()
            except ValueError:
                result = None

            return response.status_code, result

        except req.RequestException as error:
            logger.error(f"Network error: {error}")
            return None, None

    def register_student(self, data, authorization=None):
        payload = dict(data)
        if authorization:
            payload["authorization"] = authorization
        return self._post("/api/registration", payload)

    def register_person(self, data, authorization=None):
        payload = dict(data)
        if authorization:
            payload["authorization"] = authorization
        return self._post("/api/registration", payload)

    def send_attendance(self, person_type, person_id):
        return self._post(
            "/api/attendance",
            {
                "person_type": person_type,
                "person_id": person_id,
            }
        )

    def get_embeddings(self, timeout=(1.5, 15)):

        try:
            response = req.get(
                self._url + "/api/students/embeddings",
                headers=self._headers(),
                timeout=timeout
            )

            response.raise_for_status()

            result = response.json()

            if not result.get("success"):
                return None

            return result.get("students", [])

        except (req.RequestException, ValueError) as error:
            logger.error(f"Embedding download failed: {error}")
            return None




