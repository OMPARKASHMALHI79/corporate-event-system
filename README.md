# Acme Corporate Event Management API

FastAPI backend for managing events and registrations. Async SQLAlchemy 2.0 with PostgreSQL, Pydantic v2, JWT bearer tokens and Argon2 password hashing.

## Setup (Windows PowerShell)
Use Python 3.11 or 3.12. Open the project folder in VS Code.

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env`: set a real PostgreSQL asyncpg connection URL and a random JWT secret of at least 32 characters. For local practice only, `DATABASE_URL=sqlite+aiosqlite:///./events.db` also works. Never commit `.env`. For hosted PostgreSQL, configure the provider's required TLS settings; asyncpg supports `?ssl=require` in the URL. URL-encode special characters in credentials. Use a dedicated database.

```powershell
python -m app.create_admin
python -m uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs. Create an admin using the local CLI, then use Swagger's Authorize button with the admin email as username and password. Signup always creates an attendee; public users cannot assign admin roles.

## API workflow
1. POST /auth/signup for an attendee; POST /auth/login for a token (form fields username=email, password).
2. Admin POST /events with title, description, location, timezone-aware event_date and positive capacity.
3. Admin PATCH /events/{id}/status with {"status":"published"}.
4. Attendee POST /events/{id}/registrations; GET /registrations/me; DELETE /events/{id}/registrations/me.
5. Admin GET /admin/dashboard, /admin/attendees and /admin/events/{id}/attendees.
6. GET /events supports search, status, offset and limit. PATCH /events/{id} edits an open event; DELETE /events/{id} deletes an unregistered draft. Published events may be cancelled or completed. Drafts may be published or cancelled.

## Design
- `app/database.py`: settings, async engine and session dependency.
- `app/models.py`: database tables, unique registration pair and capacity constraint.
- `app/schemas.py`: request validation and response serialization; passwords never appear in responses.
- `app/auth.py`: password hashing, token creation and role dependencies.
- `app/main.py`: endpoints and business rules.
- `app/create_admin.py`: local administrator provisioning.
- `tests/test_api.py`: automated API tests using isolated in-memory SQLite.

PostgreSQL row locks serialize registration and capacity changes for an event; the unique constraint prevents duplicate registrations. SQLite is for local practice and does not provide the same concurrency guarantees. Cancelled/completed events retain registration history. Admins can inspect attendees; attendee accounts cannot be deleted through this API. Only published events are visible to attendees. For production add migrations (Alembic), rate limiting, HTTPS, secret management, monitoring and database backups. Tables are created at startup for this assignment.

## Tests
```powershell
python -m pytest -q
```
Tests cover authentication, validation, role restrictions, duplicate registration, capacity and cancellation. Test PostgreSQL concurrency separately before production use.

## Git workflow
Create a public GitHub repository, then use feature branches such as `feature/auth`, `feature/events`, `feature/registrations`, `feature/tests`; commit work on each and merge into main through pull requests. Push only after checking `.gitignore` and removing secrets. Add the actual repository URL and demo video URL here after publishing.

## Submission checklist
- Public GitHub repository with merged feature branches and commit history.
- README and requirements.txt.
- Real Swagger screenshots: login, event creation, registration and duplicate/capacity errors.
- AI_USAGE.md describing actual AI assistance and your own verification.
- Mandatory recorded demo: explain architecture, run tests, demonstrate roles, CRUD, registration rules and dashboard. Upload video and add its link here.

This starter is not a substitute for reading the grading rubric or understanding the code. Run and verify it before submission.
