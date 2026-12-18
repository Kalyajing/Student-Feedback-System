import json
import os
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from server import create_server


class OnlineFeedbackSystemTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp_dir.name, "test_feedback.db")
        self.server = create_server(host="127.0.0.1", port=0, db_path=self.db_path)
        self.port = self.server.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.tmp_dir.cleanup()

    def _request(
        self,
        path: str,
        method: str = "GET",
        body: dict | None = None,
        token: str | None = None,
    ):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {}
        if body is not None:
            headers["Content-Type"] = "application/json"
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = Request(f"{self.base_url}{path}", data=data, headers=headers, method=method)
        with urlopen(req) as resp:
            return resp.status, resp.read().decode("utf-8"), dict(resp.headers)

    def test_tc01_tc02_tc05_submit_validation_and_duplicate(self) -> None:
        # TC-03: Login with valid student credentials
        status, raw, _ = self._request(
            "/api/login",
            method="POST",
            body={"usn": "1MS22CS001", "password": "student123"},
        )
        self.assertEqual(status, 200)
        token = json.loads(raw)["token"]

        # TC-02: Submit with required fields empty -> 400 validation error
        with self.assertRaises(HTTPError) as ctx:
            self._request(
                "/api/feedback",
                method="POST",
                body={"course": "", "teaching_clarity": 4},
                token=token,
            )
        self.assertEqual(ctx.exception.code, 400)

        # TC-01: Submit feedback with valid data -> 201 saved
        payload = {
            "course": "Software Testing",
            "teaching_clarity": 5,
            "course_content": 4,
            "learning_facilities": 5,
            "comments": "Clear coverage of test cases and bug reports.",
        }
        status, raw, _ = self._request("/api/feedback", method="POST", body=payload, token=token)
        self.assertEqual(status, 201)
        created = json.loads(raw)
        self.assertEqual(created["course"], "Software Testing")

        # TC-05: Submit duplicate feedback for same course -> 409 handled
        with self.assertRaises(HTTPError) as dup_ctx:
            self._request("/api/feedback", method="POST", body=payload, token=token)
        self.assertEqual(dup_ctx.exception.code, 409)

    def test_tc04_login_incorrect_password(self) -> None:
        with self.assertRaises(HTTPError) as ctx:
            self._request(
                "/api/login",
                method="POST",
                body={"usn": "1MS22CS001", "password": "wrongpassword"},
            )
        self.assertEqual(ctx.exception.code, 401)

    def test_tc06_admin_reports_authorization(self) -> None:
        # Unauthorized access without admin token -> 401
        with self.assertRaises(HTTPError) as ctx:
            self._request("/api/admin/reports")
        self.assertEqual(ctx.exception.code, 401)

        # Admin login -> authorized report displayed
        status, raw, _ = self._request(
            "/api/login",
            method="POST",
            body={"usn": "admin", "password": "admin123"},
        )
        self.assertEqual(status, 200)
        admin_token = json.loads(raw)["token"]

        status, raw, _ = self._request("/api/admin/reports", token=admin_token)
        self.assertEqual(status, 200)
        data = json.loads(raw)
        self.assertIn("items", data)
        self.assertEqual(data["stats"]["total_courses"], 6)

    def test_admin_can_add_subject(self) -> None:
        # Unauthorized user cannot add subject
        with self.assertRaises(HTTPError) as ctx:
            self._request("/api/admin/courses", method="POST", body={"name": "Cloud Computing"})
        self.assertEqual(ctx.exception.code, 401)

        # Admin login and add subject
        _, raw, _ = self._request(
            "/api/login",
            method="POST",
            body={"usn": "admin", "password": "admin123"},
        )
        admin_token = json.loads(raw)["token"]

        status, raw, _ = self._request(
            "/api/admin/courses",
            method="POST",
            body={"name": "Cloud Computing"},
            token=admin_token,
        )
        self.assertEqual(status, 201)
        self.assertEqual(json.loads(raw)["name"], "Cloud Computing")

        _, raw, _ = self._request("/api/feedback")
        summary = json.loads(raw)
        self.assertEqual(summary["stats"]["total_courses"], 7)
        self.assertIn("Cloud Computing", summary["courses"])


if __name__ == "__main__":
    unittest.main()
