# Trekking Management Application

Flask + Vue trekking management application. The backend now supports asynchronous jobs using **Celery**, **Celery Beat**, and **Redis**:

- Daily reminders for booked users on treks starting within the next three days.
- A monthly Admin activity report in HTML and PDF, including conducted treks, participants, and popular treks.
- User-triggered CSV export of trekking history, with an email notification when the file is ready.
- Persisted job status and ownership checks before a user can inspect or download an export.

## Local development architecture

Use Python 3.10+ and the Node.js version supported by `frontend/package.json` (Node 22.18+ or 24.12+). Run Redis and MailHog in Docker, and run Flask, the Celery worker, Celery Beat, and Vite from your local terminals.

| Service | Local address | Purpose |
|---|---|---|
| Flask API | http://localhost:5000 | Backend API |
| Vue/Vite | http://localhost:5173 | Frontend |
| Redis | `localhost:6379` | Celery broker/result backend and reminder idempotency |
| MailHog inbox | http://localhost:8025 | Inspect reminder, export, and report emails |
| MailHog SMTP | `localhost:1025` | SMTP server used by Flask-Mail |

## 1. Start Redis and MailHog

From the project root:

```bash
docker compose up -d

docker compose ps
```

Redis should report healthy. MailHog's inbox is available at http://localhost:8025.

## 2. Configure the Flask backend

Open a terminal in `backend`:

```bash
cd backend
```

Create and activate a virtual environment.

**Windows PowerShell:**

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
Copy-Item .env.example .env
python -m pip install -r requirements.txt
```

**macOS/Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
cp .env.example .env
python -m pip install -r requirements.txt
```

Edit `backend/.env` if needed. The defaults target Redis and MailHog exposed on localhost. The default development administrator is:

- Email: `admin@trekking.com`
- Password: `admin123`

Change these credentials before using the app outside local development.

Start the Flask API in this terminal:

```bash
python app.py
```

The API creates any missing database tables on startup, including the `background_jobs` table. Existing SQLite data is retained.

## 3. Start a Celery worker

Open a **second** terminal in `backend`, activate the same virtual environment, and run:

**Windows PowerShell:**

```powershell
.\.venv\Scripts\Activate.ps1
python -m celery -A app.celery worker --loglevel=INFO --pool=solo
```

**macOS/Linux:**

```bash
source .venv/bin/activate
python -m celery -A app.celery worker --loglevel=INFO
```

The worker executes reminders, monthly reports, and CSV exports. Keep this terminal running.

## 4. Start Celery Beat

Open a **third** terminal in `backend`, activate the same virtual environment, and run:

**Windows PowerShell:**

```powershell
.\.venv\Scripts\Activate.ps1
python -m celery -A app.celery beat --loglevel=INFO
```

**macOS/Linux:**

```bash
source .venv/bin/activate
python -m celery -A app.celery beat --loglevel=INFO
```

Beat schedules:

- **Every day at 9:00 AM Asia/Kolkata:** send reminders for booked users on Open/Approved treks starting today through three days from today. A user receives at most one reminder per trek booking per day.
- **On the first day of each month at 9:15 AM Asia/Kolkata:** generate the previous month's report and email the Admin recipients.

Only one Beat process should run for this application/environment.

## 5. Start the Vue frontend

Use the Node.js version supported by `frontend/package.json` (Node 22.18+ or 24.12+). Open another terminal:

```bash
cd frontend
npm install
npm run dev
```

Open the Vite URL printed in the terminal, normally http://localhost:5173.

## 6. Test each milestone feature

### Trek reminders

1. Create an upcoming trek with status `Open` or `Approved` and a start date within the next three days.
2. Book that trek using a normal user account.
3. In the Admin dashboard, open **Reports** and click **Run trek reminders now**.
4. Check the Celery worker terminal and MailHog at http://localhost:8025.

The reminder job can also be tested using the Admin-only API `POST /api/admin/reminders`.

### Monthly report

1. Sign in as Admin and open **Reports**.
2. Click **Generate previous month report**.
3. When the job completes, download the HTML and PDF files from the dashboard.
4. Check MailHog for the report email and PDF attachment.

The report counts a trek as conducted when its status is `Completed` and its end date falls in the previous calendar month. Participants are `Completed` booking records on those treks. Popular treks are ranked by non-cancelled (`Booked` or `Completed`) booking records on treks whose date ranges overlap that month.

### User CSV export

1. Sign in as a normal user and open the User dashboard.
2. Click **Export History**.
3. The API queues a Celery job. Once it completes, the CSV downloads automatically and the completion email appears in MailHog.
4. The export contains booking status, trek dates, booking date, and completion details.

Exports are stored under `backend/exports`. Monthly reports are stored under `backend/reports`. These are generated artifacts; do not commit them to source control.

## Notification channel configuration

By default, jobs use email, which is wired to MailHog locally. To use another supported channel, edit `DEFAULT_NOTIFICATION_CHANNEL` in `backend/.env`:

- `email`: SMTP / MailHog. No credentials are required for the local MailHog setup.
- `gchat`: set `GCHAT_WEBHOOK_URL` to an incoming Google Chat webhook.
- `webhook`: set `NOTIFICATION_WEBHOOK_URL` to an endpoint accepting a JSON body with a `text` field.
- `sms`: set `SMS_WEBHOOK_URL` to an SMS gateway endpoint accepting `to` and `message` fields. User phone numbers are used as recipients.

The external webhook/SMS integrations are optional; only the local email path is configured by default.

## Useful commands

```bash
# Stop local infrastructure
docker compose down

# Stop and remove Redis persisted data as well (destructive)
docker compose down -v

# View infrastructure logs
docker compose logs -f redis mailhog
```

For real deployment, replace the development secrets, use a production database, secure Redis, configure a real SMTP/provider account, and serve the Flask API behind a production WSGI server.
