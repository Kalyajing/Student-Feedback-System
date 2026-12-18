# Online Student Feedback Collection System (Software Testing Mini Project)

A web-based Student Feedback Collection System built with Python (`http.server` + `sqlite3`) and HTML/CSS/JavaScript, designed according to the project modules, architecture, and test plan.

## Project File Details

| File / Folder | Purpose |
| :--- | :--- |
| `server.py` | Python backend HTTP server, SQLite database initialization (`users`, `courses`, `course_feedback` tables), session authentication, input validation, duplicate-submission prevention, and CSV export. |
| `static/index.html` | 3-screen UI layout: **Student Feedback Portal** (login/registration + demo credentials), **Submit Feedback** (course selection + 1–5 star ratings + comments), and **Admin Dashboard** (overview tiles, category bars, Add Subject, and Authorized Feedback Reports modal). |
| `static/styles.css` | Responsive styling matching the 3-screen portal design, navy/blue theme, star ratings, KPI tiles, and modals. |
| `static/app.js` | Frontend logic for login/registration, star rating interactions, feedback submission, Admin login modal, adding subjects, filtering reports, and deleting entries. |
| `tests/test_server.py` | Automated unit/integration tests covering **TC-01** through **TC-06** and Admin subject creation. |
| `feedback.db` | Auto-generated SQLite database created on first server run. |

## API Endpoints

- `POST /api/register` — Register a new student account (`usn`, `name`, `password`).
- `POST /api/login` — Authenticate student or admin and receive a Bearer token.
- `GET /api/feedback` — Public overview stats (`total_responses`, `total_courses`, `avg_teaching`, `avg_course`, `avg_facilities`, `courses`).
- `POST /api/feedback` — Submit course feedback (prevents duplicate feedback per `usn` + `course`).
- `GET /api/admin/reports` — Admin-only detailed feedback report list.
- `POST /api/admin/courses` — Admin-only endpoint to add a new subject/course.
- `DELETE /api/feedback/<id>` — Admin-only endpoint to delete a feedback record.
- `GET /api/export` — Download all feedback records as `student_feedback_report.csv`.

## Demo Credentials

- **Student 1:** `1MS22CS001` / `student123`
- **Student 2:** `1MS22CS002` / `student123`
- **Admin:** `admin` / `admin123`

## How to Run

```powershell
python server.py
```

Open `http://127.0.0.1:8000` in your browser.

## How to Run Tests

```powershell
python -m unittest discover -s tests -v
```
