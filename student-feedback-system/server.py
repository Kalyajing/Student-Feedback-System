import csv
import hashlib
import io
import json
import mimetypes
import os
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "feedback.db")

COURSES = [
    "Software Testing",
    "Software Engineering",
    "Database Management Systems",
    "Operating Systems",
    "Computer Networks",
    "Web Technologies",
]

# In-memory session store: token -> {"role": "student"|"admin", "usn": str}
SESSIONS: dict[str, dict] = {}


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def init_db(db_path: str = DEFAULT_DB_PATH) -> None:
    """Create database tables and seed default demo accounts and courses if empty."""
    with closing(sqlite3.connect(db_path)) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS courses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                usn TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'student'
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS course_feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                usn TEXT NOT NULL,
                course TEXT NOT NULL,
                teaching_clarity INTEGER NOT NULL CHECK(teaching_clarity BETWEEN 1 AND 5),
                course_content INTEGER NOT NULL CHECK(course_content BETWEEN 1 AND 5),
                learning_facilities INTEGER NOT NULL CHECK(learning_facilities BETWEEN 1 AND 5),
                comments TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(usn, course)
            )
            """
        )
        for course_name in COURSES:
            conn.execute(
                "INSERT OR IGNORE INTO courses (name) VALUES (?)",
                (course_name,),
            )
        # Seed default student and admin accounts if not present
        conn.execute(
            "INSERT OR IGNORE INTO users (usn, name, password_hash, role) VALUES (?, ?, ?, ?)",
            ("1MS22CS001", "Demo Student 1", hash_password("student123"), "student"),
        )
        conn.execute(
            "INSERT OR IGNORE INTO users (usn, name, password_hash, role) VALUES (?, ?, ?, ?)",
            ("1MS22CS002", "Demo Student 2", hash_password("student123"), "student"),
        )
        conn.execute(
            "INSERT OR IGNORE INTO users (usn, name, password_hash, role) VALUES (?, ?, ?, ?)",
            ("admin", "Faculty Admin", hash_password("admin123"), "admin"),
        )
        conn.commit()


def validate_payload(data: dict, usn_override: str | None = None) -> tuple[dict | None, str | None]:
    """Validate and normalize a course feedback submission payload."""
    if not isinstance(data, dict):
        return None, "Request body must be a JSON object."

    usn = (usn_override or str(data.get("usn", ""))).strip()
    if not usn:
        return None, "USN / Student ID is required."

    course = str(data.get("course", "")).strip()
    if not course:
        return None, "Please select a course."

    ratings = {}
    for field in ("teaching_clarity", "course_content", "learning_facilities"):
        try:
            val = int(data.get(field))
        except (TypeError, ValueError):
            return None, f"{field.replace('_', ' ').title()} rating (1–5) is required."
        if val < 1 or val > 5:
            return None, f"{field.replace('_', ' ').title()} must be between 1 and 5."
        ratings[field] = val

    comments = str(data.get("comments", "")).strip()

    return {
        "usn": usn[:40],
        "course": course[:100],
        "teaching_clarity": ratings["teaching_clarity"],
        "course_content": ratings["course_content"],
        "learning_facilities": ratings["learning_facilities"],
        "comments": comments[:1000],
    }, None


def get_feedback_summary(db_path: str = DEFAULT_DB_PATH, include_items: bool = False) -> dict:
    """Fetch aggregated statistics and optionally detailed feedback rows."""
    with closing(sqlite3.connect(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        course_rows = conn.execute(
            "SELECT name FROM courses ORDER BY id ASC"
        ).fetchall()
        rows = conn.execute(
            "SELECT * FROM course_feedback ORDER BY id DESC"
        ).fetchall()

    courses = [row["name"] for row in course_rows]
    items = [dict(row) for row in rows]
    total = len(items)

    if total == 0:
        stats = {
            "total_responses": 0,
            "total_courses": len(courses),
            "avg_teaching": 0.0,
            "avg_course": 0.0,
            "avg_facilities": 0.0,
        }
    else:
        stats = {
            "total_responses": total,
            "total_courses": len(courses),
            "avg_teaching": round(sum(i["teaching_clarity"] for i in items) / total, 2),
            "avg_course": round(sum(i["course_content"] for i in items) / total, 2),
            "avg_facilities": round(sum(i["learning_facilities"] for i in items) / total, 2),
        }

    result = {"courses": courses, "stats": stats}
    if include_items:
        result["items"] = items
    return result


class FeedbackHandler(BaseHTTPRequestHandler):
    """HTTP request handler for the Online Student Feedback Collection System."""

    db_path = DEFAULT_DB_PATH

    def log_message(self, format: str, *args) -> None:
        pass

    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, filepath: str) -> None:
        if not os.path.isfile(filepath):
            self.send_error(404, "File not found")
            return
        mime_type, _ = mimetypes.guess_type(filepath)
        with open(filepath, "rb") as f:
            content = f.read()
        self.send_response(200)
        self.send_header("Content-Type", mime_type or "application/octet-stream")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _read_json(self) -> tuple[dict | None, str | None]:
        try:
            length = int(self.headers.get("Content-Length", 0))
        except ValueError:
            return None, "Invalid Content-Length"
        raw_body = self.rfile.read(length)
        try:
            return json.loads(raw_body.decode("utf-8")), None
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None, "Invalid JSON body"

    def _get_session(self) -> dict | None:
        auth = self.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            token = auth[7:].strip()
            return SESSIONS.get(token)
        return None

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/feedback":
            self._send_json(200, get_feedback_summary(self.db_path, include_items=False))
            return

        if path == "/api/student/my-feedback":
            session = self._get_session()
            if not session:
                self._send_json(401, {"error": "Unauthorized: Student login required."})
                return
            with closing(sqlite3.connect(self.db_path)) as conn:
                conn.row_factory = sqlite3.Row
                rows = conn.execute(
                    "SELECT * FROM course_feedback WHERE usn = ? ORDER BY id DESC",
                    (session["usn"],),
                ).fetchall()
            self._send_json(200, {"items": [dict(r) for r in rows]})
            return

        if path == "/api/admin/reports":
            session = self._get_session()
            if not session or session.get("role") != "admin":
                self._send_json(401, {"error": "Unauthorized: Admin login required to view reports."})
                return
            self._send_json(200, get_feedback_summary(self.db_path, include_items=True))
            return

        if path == "/api/export":
            summary = get_feedback_summary(self.db_path, include_items=True)
            output = io.StringIO()
            writer = csv.writer(output)
            writer.writerow(
                [
                    "ID",
                    "USN / Student ID",
                    "Course",
                    "Teaching Clarity",
                    "Course Content",
                    "Learning Facilities",
                    "Comments",
                    "Submitted At (UTC)",
                ]
            )
            for item in summary["items"]:
                writer.writerow(
                    [
                        item["id"],
                        item["usn"],
                        item["course"],
                        item["teaching_clarity"],
                        item["course_content"],
                        item["learning_facilities"],
                        item["comments"],
                        item["created_at"],
                    ]
                )
            csv_bytes = output.getvalue().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header(
                "Content-Disposition",
                'attachment; filename="student_feedback_report.csv"',
            )
            self.send_header("Content-Length", str(len(csv_bytes)))
            self.end_headers()
            self.wfile.write(csv_bytes)
            return

        rel_path = "index.html" if path == "/" else path.lstrip("/")
        safe_path = os.path.normpath(os.path.join(STATIC_DIR, rel_path))
        if not safe_path.startswith(os.path.abspath(STATIC_DIR)):
            self.send_error(403, "Forbidden")
            return
        self._send_file(safe_path)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)

        if parsed.path == "/api/register":
            data, err = self._read_json()
            if err:
                self._send_json(400, {"error": err})
                return
            usn = str((data or {}).get("usn", "")).strip()
            name = str((data or {}).get("name", "")).strip() or usn
            password = str((data or {}).get("password", "")).strip()
            if not usn or not password:
                self._send_json(400, {"error": "USN / Student ID and Password are required."})
                return
            try:
                with closing(sqlite3.connect(self.db_path)) as conn:
                    conn.execute(
                        "INSERT INTO users (usn, name, password_hash, role) VALUES (?, ?, ?, 'student')",
                        (usn[:40], name[:80], hash_password(password)),
                    )
                    conn.commit()
            except sqlite3.IntegrityError:
                self._send_json(409, {"error": "Student ID already registered."})
                return
            self._send_json(201, {"usn": usn[:40], "name": name[:80], "role": "student"})
            return

        if parsed.path == "/api/login":
            data, err = self._read_json()
            if err:
                self._send_json(400, {"error": err})
                return
            usn = str((data or {}).get("usn", "")).strip()
            password = str((data or {}).get("password", "")).strip()
            if not usn or not password:
                self._send_json(400, {"error": "USN / Student ID and Password are required."})
                return

            with closing(sqlite3.connect(self.db_path)) as conn:
                conn.row_factory = sqlite3.Row
                user = conn.execute(
                    "SELECT usn, name, password_hash, role FROM users WHERE usn = ?",
                    (usn,),
                ).fetchone()

            if not user or user["password_hash"] != hash_password(password):
                self._send_json(401, {"error": "Invalid credentials. Please check your USN and password."})
                return

            token = secrets.token_hex(16)
            SESSIONS[token] = {"usn": user["usn"], "name": user["name"], "role": user["role"]}
            self._send_json(
                200,
                {
                    "token": token,
                    "usn": user["usn"],
                    "name": user["name"],
                    "role": user["role"],
                },
            )
            return

        if parsed.path == "/api/admin/courses":
            session = self._get_session()
            if not session or session.get("role") != "admin":
                self._send_json(401, {"error": "Unauthorized: Admin login required to add subjects."})
                return
            data, err = self._read_json()
            if err:
                self._send_json(400, {"error": err})
                return
            name = str((data or {}).get("name", "")).strip()
            if not name:
                self._send_json(400, {"error": "Subject / Course name is required."})
                return
            try:
                with closing(sqlite3.connect(self.db_path)) as conn:
                    conn.execute("INSERT INTO courses (name) VALUES (?)", (name[:100],))
                    conn.commit()
            except sqlite3.IntegrityError:
                self._send_json(409, {"error": f"Subject '{name}' already exists."})
                return
            self._send_json(201, {"name": name[:100]})
            return

        if parsed.path != "/api/feedback":
            self._send_json(404, {"error": "Endpoint not found"})
            return

        data, err = self._read_json()
        if err:
            self._send_json(400, {"error": err})
            return

        session = self._get_session()
        usn_override = session["usn"] if session else None
        cleaned, error = validate_payload(data, usn_override=usn_override)
        if error:
            self._send_json(400, {"error": error})
            return

        created_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        try:
            with closing(sqlite3.connect(self.db_path)) as conn:
                cursor = conn.execute(
                    """
                    INSERT INTO course_feedback (
                        usn, course, teaching_clarity,
                        course_content, learning_facilities,
                        comments, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        cleaned["usn"],
                        cleaned["course"],
                        cleaned["teaching_clarity"],
                        cleaned["course_content"],
                        cleaned["learning_facilities"],
                        cleaned["comments"],
                        created_at,
                    ),
                )
                conn.commit()
                new_id = cursor.lastrowid
        except sqlite3.IntegrityError:
            self._send_json(
                409,
                {"error": f"Duplicate submission: feedback for '{cleaned['course']}' has already been submitted for {cleaned['usn']}."},
            )
            return

        self._send_json(201, {"id": new_id, **cleaned, "created_at": created_at})

    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        prefix = "/api/feedback/"
        if not parsed.path.startswith(prefix):
            self._send_json(404, {"error": "Endpoint not found"})
            return

        session = self._get_session()
        if not session or session.get("role") != "admin":
            self._send_json(401, {"error": "Unauthorized: Admin login required."})
            return

        raw_id = parsed.path[len(prefix):]
        try:
            item_id = int(raw_id)
        except ValueError:
            self._send_json(400, {"error": "Invalid feedback ID"})
            return

        with closing(sqlite3.connect(self.db_path)) as conn:
            cursor = conn.execute("DELETE FROM course_feedback WHERE id = ?", (item_id,))
            conn.commit()
            deleted = cursor.rowcount

        if deleted == 0:
            self._send_json(404, {"error": "Feedback entry not found"})
            return
        self._send_json(200, {"deleted": item_id})


def create_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    db_path: str = DEFAULT_DB_PATH,
) -> ThreadingHTTPServer:
    """Initialize the database and return a configured HTTP server."""
    init_db(db_path)

    class ConfiguredHandler(FeedbackHandler):
        pass

    ConfiguredHandler.db_path = db_path
    return ThreadingHTTPServer((host, port), ConfiguredHandler)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    server = create_server(port=port)
    print(f"Online Student Feedback Collection System running at http://127.0.0.1:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
        server.server_close()
