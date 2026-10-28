# CampusIQ — Smart Campus LMS

A full-stack college mini-project MVP built with React + Vite, Flask, SQLAlchemy, and SQLite. Includes student/admin login, mandatory timetable upload during student registration, faculty directory seeded from the provided faculty dataset, courses, personal attendance tracking, assignments/submissions, announcements, notifications, timetable entries, and Super Admin user-role management.

## Requirements
- Python 3.10+ (Python 3.12 recommended)
- Node.js 20+ and npm
- Windows, macOS, or Linux

## Run on Windows
Open two terminals in the `CampusIQ` folder.

### 1. Backend
```bat
cd backend
py -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python app.py
```
The Flask API runs at `http://127.0.0.1:5000`. On first start it creates `backend/campusiq.db`, seeds faculty records, demo accounts, sample courses, one sample assignment, and a demo announcement.

### 2. Frontend
In a second terminal:
```bat
cd frontend
npm install
npm run dev
```
Open the Vite URL printed in the terminal (normally `http://127.0.0.1:5173`).

## Demo accounts
| Role | Email | Password |
|---|---|---|
| Student | `student@campusiq.local` | `Student@123` |
| Professor | `professor@campusiq.local` | `Professor@123` |
| Super Admin | `superadmin@campusiq.local` | `CampusIQ@123` |

These are local demonstration credentials only. Change/remove them before deployment. Demo student has a placeholder timetable filename so the dashboard can be demonstrated without re-registering; new student registration requires a real timetable upload.

## Main workflows
- Student registration requires name, email, UID, password, department, year, and a timetable file.
- Student dashboard shows enrolled courses, pending work, announcements, and personal attendance summary.
- Personal attendance is self-reported and is explicitly separate from official attendance. Record YES/NO for a subject and date; recording the same subject/date again updates the entry.
- Admin roles can create courses, assignments, and announcements. Super Admin can manage account roles and see the faculty directory.
- Timetable files are stored in `backend/uploads`; uploaded files are limited to 12 MB and an allowlist of common document/image formats.
- The supplied PDF does not include student data, faculty emails, course allocations, or official timetables. These are not fabricated. Demo courses/assignment are labelled demonstration content in the UI/README context.

## Reset demo database
Stop the backend, then delete `backend/campusiq.db`. Restart `python app.py`; the database and seeded demo data will be recreated. Back up any data first because this deletes local records.

## Important limitations / next steps
This is a functional mini-project MVP, not a production-ready university deployment. Review and test role permissions before real use. File downloads should have stricter resource-ownership checks in a production system. Timetable upload stores the original file but does not automatically extract its contents; coordinators can create structured entries in the Timetable page. Email delivery, live push notifications, full grading UI, database migrations, and production deployment are not included. Demo account credentials and the development secret must be replaced before deployment.


## File attachments (new)
- Students can submit PDF, DOC, or DOCX files with assignment text.
- Authorized staff can attach PDF, DOC, DOCX, PNG, or JPG files to assignments and announcements.
- Uploads are limited by Flask's `MAX_CONTENT_LENGTH` (12 MB per request) and file extensions are allowlisted.
- The backend serves authenticated downloads at `/api/files/<stored-filename>`.
- For Render production, attach a persistent disk and set `UPLOAD_FOLDER` to its mount path (for example `/var/data/uploads`). Without a persistent disk or object storage, uploaded files on the service filesystem may be lost on redeploy/restart.
- Existing SQLite databases receive additive `attachment_filename` columns on startup; no database reset is required.
