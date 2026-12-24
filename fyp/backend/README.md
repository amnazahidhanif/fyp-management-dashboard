# FYP backend (FastAPI), step 6

Login, sign-up, coordinator approval and staff invites. Run every command in **PowerShell**.

## What it does
| Part | Endpoints |
|---|---|
| Login | `POST /auth/login` (JSON, for React), `POST /auth/token` (form, for the Authorize button), `POST /auth/logout`, `GET /auth/me` |
| Sign-up (account starts as `pending`) | `POST /auth/signup/student`, `POST /auth/signup/industry`, `GET /public/batches` |
| Coordinator approval | `GET /coordinator/pending-users`, `POST /coordinator/users/{id}/approve`, `POST /coordinator/users/{id}/reject` |
| Marking setup (step 7) | `GET/POST /coordinator/batches`, `PATCH /coordinator/batches/{id}`, `GET/POST /coordinator/schemes`, `GET/DELETE /coordinator/schemes/{id}`, `POST /coordinator/schemes/{id}/components`, `PUT/DELETE /coordinator/components/{id}`, `PUT/DELETE /coordinator/components/{id}/rubric` |
| Project ideas (step 8) | industry: `GET/POST /industry/projects`, `PUT/DELETE /industry/projects/{id}`; coordinator: `GET /coordinator/projects`, `PUT /coordinator/projects/{id}`, `POST .../approve`, `POST .../reject`; student: `GET /student/projects` |
| Eligibility (step 9a) | student: `GET/POST /student/eligibility` (form with PDF); coordinator: `GET /coordinator/eligibility?filter=pending|all`, `POST /coordinator/eligibility/{id}/verify`, `GET .../transcript` |
| Groups (step 9b, 9c) | student: `GET/POST /student/group`, `GET /student/group/candidates`, `POST /student/group/invite`, `DELETE /student/group/invites/{id}`, `POST /student/group/leave`, `GET /student/invitations`, `POST /student/invitations/{id}/accept|decline`, `GET /student/supervisors`, `POST/DELETE /student/group/supervisor-requests`; supervisor: `GET /supervisor/requests`, `POST /supervisor/requests/{id}/accept|reject`, `GET /supervisor/groups`; coordinator: `GET /coordinator/groups` |
| Staff invites | `POST /coordinator/staff`, `GET /coordinator/staff`, `POST /coordinator/staff/{id}/resend-invite`, `GET /auth/invite/{token}`, `POST /auth/accept-invite` |

Invite links are not emailed yet (no mail server). The API returns the link and also prints it in the server window.
Only a SHA-256 hash of the invite token is stored in the database. Links expire after 7 days and work once.

## Run it
```powershell
cd C:\Users\dija3\Desktop\fyp\backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
Open http://127.0.0.1:8000/docs. Stop the server with `Ctrl+C`.

The database login is read from `backend\.env` if it exists, otherwise from `database\.env`, so you can skip creating one for now.
To keep people logged in across restarts, create `backend\.env` (copy `.env.example`) and set `JWT_SECRET` to long random text. To make some:
```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

## Try the whole flow in /docs
1. `POST /auth/login` with `coordinator@fyp.test` / `Password123!`. Copy the `access_token`.
2. Click **Authorize** (top right), paste the token (or log in there with the same email and password). Now the coordinator routes work.
3. `POST /auth/signup/student` with batch_id `3`, then try to log in: you get "waiting for approval".
4. `GET /coordinator/pending-users`, then `POST /coordinator/users/{id}/approve`. The login now works.
5. `POST /coordinator/staff` to create a supervisor. Copy the `token=` part of `invite_url`, then `POST /auth/accept-invite` with that token and a new password. Then log in as that supervisor.

## Tests
Needs the seeded database (run `python seed.py` in `database\` first). With the backend venv active:
```powershell
cd C:\Users\dija3\Desktop\fyp\backend
pytest -q
```
Expected: `37 passed`. The tests create accounts named `pytest_...@fyp.test` and delete them afterwards.

## Notes for step 9 (no schema change)
- A pending group invitation is a `Group_membership` row with status `Invited`; it later becomes `Active`, `Declined` or `Withdrawn`. `Active` and `Left` are the original values.
- Group status: `Forming` (fewer than 2 active members), `Formed` (2 to 4, no supervisor), `Active` (a supervisor accepted). Once Active, membership is locked.
- A group sends one supervisor request at a time; no ranking. The supervisor accepts or rejects.
- Uploaded transcripts are saved in `backend\uploads\transcripts` (not in Git). The database keeps only the path.
- Eligibility rule: 100 earned credit hours (`MIN_CREDITS` in `app\config.py`).
