# Free Cloud Deployment Guide

Netlify only hosts static frontends (the React/Vite app in `fyp/frontend`). It cannot run the Python FastAPI backend (`fyp/backend`) or host a MySQL database (`fyp/database`).

To deploy the full FYP Management System for **free** (no credit card required), host each part on a dedicated free service:

| Layer | Folder | Platform | Notes |
| --- | --- | --- | --- |
| **Database** (MySQL-compatible) | `fyp/database` | **TiDB Cloud Starter** | 5 GB free, public TLS endpoint. Supports all 62 foreign keys and 28 `CHECK` constraints in `schema.sql` (no triggers/stored procedures/functions/events used). |
| **Backend** (FastAPI) | `fyp/backend` | **Render** | Free web service (750 hrs/mo). Sleeps after 15 min idle (~50s wake-up). |
| **Frontend** (React 19 + Vite) | `fyp/frontend` | **Netlify** | Free static hosting with HTTPS and SPA routing. |

---

## Changes Included on This Branch

1. **Optional TLS/SSL for cloud MySQL** (`fyp/backend/app/config.py`, `fyp/backend/app/database.py`):
   - Controlled by `DB_SSL` (`true` / `1` / `yes`) and optional `DB_SSL_CA` (path to custom CA cert).
   - Unset by default, so local MySQL continues to work unchanged.
2. **SPA routing on Netlify** (`fyp/frontend/public/_redirects`):
   - Contains `/* /index.html 200` so refreshing React Router paths like `/coordinator/panels` works instead of returning 404.
3. **Environment template update** (`fyp/backend/.env.example`):
   - Documents `DB_SSL` and `DB_SSL_CA`.

---

## Step 1: Create & Populate the Database (TiDB Cloud Starter)

1. Sign up at <https://tidbcloud.com/> and create a **Starter (Free)** cluster.
2. Open the cluster's **Connect** dialog and note:
   - **Host** (e.g. `gateway01.us-east-1.prod.aws.tidbcloud.com`)
   - **Port** (`4000`)
   - **User**
   - **Password** (generate one and save it)
3. Create the `fyp_db` database in the TiDB SQL Editor:
   ```sql
   CREATE DATABASE IF NOT EXISTS fyp_db;
   ```
4. Import your SQL dump (`fyp/database/fyp_db_dump.sql`):
   - Note: `fyp_db_dump.sql` is ignored by Git (`.gitignore`), so import it directly from your PC.
   - Using MySQL CLI (Windows PowerShell):
     ```powershell
     cmd /c "mysql -h <HOST> -P 4000 -u <USER> -p --ssl-mode=VERIFY_IDENTITY fyp_db < fyp\database\fyp_db_dump.sql"
     ```
   - Or import `fyp/database/fyp_db_dump.sql` via MySQL Workbench (enable SSL) or the TiDB Cloud SQL Editor.
   - To create empty tables instead, run `fyp/database/schema.sql`.

*(Alternatives: **Raff Managed MySQL** offers a native MySQL 8.4 free tier; **FreeSQLDatabase** works only for very small test datasets. Aiven no longer offers a free MySQL tier.)*

---

## Step 2: Push Your Branch to GitHub

Confirm that no secrets or generated files are staged (`.env`, `.venv/`, `node_modules/`, `dist/`, `uploads/`, and `fyp_db_dump.sql` are already ignored by `.gitignore`), then push:

```powershell
git push -u origin feature/cloud-deployment
```

*(Or merge `feature/cloud-deployment` into `master` first and deploy from `master`.)*

---

## Step 3: Deploy the FastAPI Backend on Render

1. Go to <https://render.com/> → **New** → **Web Service**.
2. Connect your GitHub repository and select the branch you pushed (`feature/cloud-deployment` or `master`).
3. Configure the service:
   - **Root Directory**: `fyp/backend`
   - **Runtime**: `Python 3`
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - **Instance Type**: `Free`
4. Add these **Environment Variables**:

   | Key | Value |
   | --- | --- |
   | `DB_HOST` | Your TiDB Cloud host |
   | `DB_PORT` | `4000` |
   | `DB_USER` | Your TiDB Cloud user |
   | `DB_PASSWORD` | Your TiDB Cloud password |
   | `DB_NAME` | `fyp_db` |
   | `DB_SSL` | `true` |
   | `JWT_SECRET` | A long random string (generate with `python -c "import secrets; print(secrets.token_hex(32))"`) |
   | `JWT_HOURS` | `8` |
   | `FRONTEND_URL` | `http://localhost:5173` *(update in Step 5)* |
   | `LOCAL_UTC_OFFSET_HOURS` | `5` *(optional; defaults to `5` for Pakistan)* |

   *(If a different MySQL host gives you a custom CA certificate file, set `DB_SSL_CA` to its path.)*

5. Click **Create Web Service** and wait for the deploy to finish.
6. Copy your Render URL (e.g. `https://fyp-backend.onrender.com`) and verify it:
   - Open `https://<your-render-url>/health`
   - Expected response: `{"status":"ok","database":"fyp_db"}`

---

## Step 4: Deploy the React Frontend on Netlify

1. Go to <https://www.netlify.com/> → **Add new site** → **Import an existing project**.
2. Connect the same GitHub repository and choose your branch.
3. Configure build settings:
   - **Base directory**: `fyp/frontend`
   - **Build command**: `npm run build`
   - **Publish directory**: `dist` *(resolved inside `fyp/frontend`)*
4. Add this **Environment Variable**:

   | Key | Value |
   | --- | --- |
   | `VITE_API_URL` | `https://<your-render-url>` *(no trailing slash)* |

5. Click **Deploy site** and copy your live Netlify URL (e.g. `https://your-fyp.netlify.app`).

---

## Step 5: Link CORS & Invite Links (Important)

1. Go back to your **Render** service → **Environment**.
2. Update `FRONTEND_URL` to your exact Netlify URL (no trailing slash), e.g.:
   ```text
   https://your-fyp.netlify.app
   ```
3. Save changes and trigger a manual redeploy/restart so FastAPI allows requests from Netlify and generates correct staff invite links.

---

## Step 6: Smoke Test

1. Open your Netlify URL.
2. Log in with the demo account (if you imported `fyp_db_dump.sql`):
   - **Email**: `coordinator@fyp.test`
   - **Password**: `Password123!`
3. Refresh a nested route (e.g. `/coordinator/panels`) to confirm `_redirects` serves `index.html` without a 404.

---

## Important Caveats

- **Uploaded files are ephemeral on Render free tier.** `fyp/backend/app/config.py` saves uploaded PDFs/docs/marksheets to local disk (`backend/uploads/`). Render's free tier resets its disk whenever the service restarts or redeploys. For persistent file storage in production, switch uploads to a free object store (e.g. Cloudflare R2 or Supabase Storage).
- **Cold starts.** Render free services spin down after 15 minutes of inactivity. Open `https://<your-render-url>/health` about 1 minute before a demo to wake it up.
- **Changing `VITE_API_URL` requires a rebuild.** Vite bakes `VITE_*` variables into the bundle at build time, so if your Render URL ever changes, redeploy Netlify after updating it.
- **Local demo fallback.** If you just need a temporary public link from your PC using local MySQL, you can still run `fyp/scripts/share.py` (Cloudflare quick tunnel).
