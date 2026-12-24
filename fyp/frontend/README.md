# FYP frontend (React + Vite), step 6b

Screens: Login, Student sign-up, Industry partner sign-up, Accept invite (set password),
and for the coordinator: Approvals and Staff (create staff, copy invite link).
Other roles land on a placeholder home page until their features are built.

Run these in **PowerShell**. The backend must be running first (see `backend\README.md`).

## First time
```powershell
cd C:\Users\dija3\Desktop\fyp\frontend
npm install
```

## Every time
Terminal 1 (backend, with the backend venv active):
```powershell
cd C:\Users\dija3\Desktop\fyp\backend
.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --port 8000
```
Terminal 2 (frontend):
```powershell
cd C:\Users\dija3\Desktop\fyp\frontend
npm run dev
```
Open http://localhost:5173

The port is fixed to 5173 because the backend only allows that address (CORS). If Vite says the port is in use, close the other terminal that runs it.
If the backend is not on http://127.0.0.1:8000, copy `.env.example` to `.env` and change `VITE_API_URL`.

## Try it
1. Log in as `coordinator@fyp.test` / `Password123!`.
2. Open **Staff**, create a supervisor, copy the invite link.
3. Open the link in a private window, set a password, log in as that supervisor.
4. In another private window use **Student sign-up**, then approve the student under **Approvals**.
