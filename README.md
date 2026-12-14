# ByteCode

ByteCode is a self-hosted DSA and campus placement preparation platform. Its default local setup stores accounts, questions, assessments, submissions, proctor events, analytics, and preferences in `backend/campusprep.db` and does not call external APIs. Production can use Supabase for PostgreSQL and private media storage.

## Local setup (PowerShell)

```powershell
python -m pip install -r backend/requirements.txt
python -m alembic -c backend/alembic.ini upgrade head
python backend/scripts/seed.py
py backend/scripts/create_admin.py
npm install
```

Start each process in its own terminal from the project root:

```powershell
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

```powershell
python backend/scripts/run_judge_worker.py
```

```powershell
npm run dev
```

Open `http://127.0.0.1:5173`; API docs are at `http://127.0.0.1:8000/docs`.

The built-in local judge supports the restricted Python submission runtime. It uses process time and memory limits plus a syntax allowlist that blocks imports, filesystem/network access, reflection, and dunder attributes. The problem workspace shows progressive hints, editorial notes, and live persisted judge history. The language capability endpoint reports local toolchain detection; JavaScript, Java, and C++ remain disabled until an OS-level isolation backend is configured. Installed compilers alone do not safely isolate arbitrary student code.

Students can create an account from the login screen; email and roll number are unique within the selected college, and signup signs the student in immediately. Profile photos are validated PNG/JPEG/WebP files up to 3 MB and referenced from the user row. In local development, image files use the ignored `backend/uploads/` directories; when Supabase Storage is configured, images use a private bucket and continue to be served through the app's authorization checks. Structured per-problem notes are stored by student and question and also appear in My Notes.

Students can start a private, college-scoped support conversation from Messages; authenticated campus administrators and faculty can reply from Student messages. Chat attachments accept validated PNG/JPEG/WebP images up to 5 MB. Students can hide their own sent messages from their view, while campus administrators can remove any message for everyone.

## Production database and server checklist

- Provision and back up a database you own. Set `DATABASE_URL` to its SQLAlchemy URL in `backend/.env`; PostgreSQL uses `postgresql+psycopg://...` and MySQL uses `mysql+pymysql://...`. Install the matching driver in the backend environment.
- Back up `backend/uploads/avatars/` and `backend/uploads/chat/` alongside database backups for local deployments. For production, configure private object storage and back up that storage as well; the database stores each file's generated filename.
- Use a fresh database for MySQL/PostgreSQL with the current migrations. Migration `0005` intentionally refuses automatic table rebuilds when a legacy server schema has drift; review and apply dialect-specific DDL before moving existing data.
- Generate a unique high-entropy `JWT_SECRET` and set `ENVIRONMENT=production` before exposing the service. Seed scripts do not create demo accounts or sample student activity.
- Set `FRONTEND_ORIGINS` to the exact trusted frontend origins (comma-separated). Do not use wildcard origins with credentials.
- Keep the API and judge worker on private interfaces, restrict database network access, configure database backups/restore drills, and monitor worker/API logs. The current restricted Python runtime is intended for a trusted local setup; it is not a hardened hostile multi-tenant sandbox.
- Build and serve the frontend from your own host. `VITE_API_BASE_URL` may be set at build time when the API is not behind the same origin; the Vite development proxy is local-only.
- App records remain in the configured database; uploaded images use the configured private media bucket.

## Free public preview

The Render blueprint uses a free web service and prompts for `DATABASE_URL`, `SUPABASE_URL`, and `SUPABASE_SERVICE_ROLE_KEY`. Create a Supabase project, set its PostgreSQL connection URL in Render using the `postgresql+psycopg://` driver form, and copy its Project URL and service-role key into the matching Render environment variables. Keep the service-role key private and only in backend environment settings. On startup, the app creates a private `campusprep-media` bucket restricted to PNG/JPEG/WebP files up to 5 MB. Uploads and downloads go through the backend, preserving the existing chat authorization checks. The container runs Alembic migrations and the base seed before starting the API. Render generates `JWT_SECRET`; `ENABLE_CODE_JUDGE` stays `false` so public visitors cannot run submitted code.

Free hosting is suitable only for a preview: Render free web services sleep after inactivity and have ephemeral local filesystems. Supabase Free can pause after inactivity and has storage limits. The Supabase database and private media bucket hold app data and uploads across Render restarts, but do not use free-tier services for irreplaceable production data.

The first campus administrator must be created after deployment. Set `DATABASE_URL` locally to the same Supabase connection URL and run `py backend/scripts/create_admin.py`; do not commit or share the connection URL.

## Database configuration

Copy `backend/.env.example` to `backend/.env` to configure the local SQLite path, JWT secret, and CORS origins. For a new MySQL/PostgreSQL database, configure your own `DATABASE_URL` and install the matching SQLAlchemy driver. To use Supabase Storage outside the public deployment, also set `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY`. Revision `0005` verifies clean metadata for server databases; it refuses to rebuild a legacy server schema automatically. The included SQLite importer can move reconciled SQLite data into a fresh migrated destination.

To inspect the current configured schema without modifying it:

```powershell
python backend/scripts/audit_schema.py
```

Create a real college administrator account locally with `py backend/scripts/create_admin.py`. The command prompts for the approved college, administrator name/email, and a password without storing credentials in source code.

The seed script creates the initial college and lookup options. It does not create demo users, student progress, or assessments, and it does not modify the question catalog by default.
