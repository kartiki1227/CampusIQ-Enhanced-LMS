# CampusIQ — Smart Campus LMS

A full-stack college mini-project built with React + Vite, Flask, SQLAlchemy, and SQLite. It includes student/admin login, mandatory timetable upload during student registration, faculty directory, courses, personal attendance, assignments/submissions, announcements, notifications, timetable entries, and Super Admin user-role management.

## Run locally (Windows)

Open two terminals in the `CampusIQ12` folder.

### Backend
```bat
cd backend
py -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python app.py
```
The API runs at `http://127.0.0.1:5000`; health check: `http://127.0.0.1:5000/api/health`.

### Frontend
In a second terminal:
```bat
cd frontend
npm install
npm run dev
```
Open the Vite URL shown in the terminal (normally `http://127.0.0.1:5173`).

## Demo accounts

| Role | Email | Password |
|---|---|---|
| Student | `student@campusiq.local` | `Student@123` |
| Professor | `professor@campusiq.local` | `Professor@123` |
| Super Admin | `superadmin@campusiq.local` | `CampusIQ@123` |

These are demonstration credentials. Replace/remove them before real deployment. The demo student has a placeholder timetable filename so the dashboard can be demonstrated; new student registration requires an actual timetable upload.

## Deploy to Render + Vercel

### Render (Flask backend)
- Repository root directory: `CampusIQ12/backend`
- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn app:app`
- Add environment variable `SECRET_KEY` with a long random value.
- The health endpoint is `/api/health`.

### Vercel (React frontend)
- Root directory: `CampusIQ12/frontend`
- Framework: Vite
- Build command: `npm run build`
- Output directory: `dist`
- Add environment variable `VITE_API_URL` for Production:
  `https://campusiq-enhanced-lms.onrender.com/api`
- Redeploy after changing environment variables.

The backend CORS settings allow the production Vercel domain and preview URLs matching this CampusIQ Vercel project, as well as local Vite development.

## Main workflows and limitations
- Student registration requires name, email, UID, password, department, year, and a timetable file.
- Personal attendance is self-reported and separate from official attendance.
- Staff roles can create courses, assignments, and announcements. Super Admin can manage account roles.
- Uploaded files are stored under `backend/uploads` and limited to 12 MB. On Render, use a persistent disk or object storage if uploaded files must survive restarts/redeploys.
- Timetable upload stores the original file; it does not automatically extract timetable entries.
- This is a functional mini-project MVP, not a production-ready university deployment. Review permissions, demo credentials, and storage before real use.
