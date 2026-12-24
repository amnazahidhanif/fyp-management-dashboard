# FYP database: setup on Windows

Files in this folder: `schema.sql` (41 tables), `seed.py` (dummy data), `checks.sql` + `run_checks.py` (verification).

## 1. Check MySQL is running
Open **PowerShell**:
```powershell
Get-Service MySQL*          # Status should be Running
```
Test the login (the path may differ; the `8.0` folder name is the version):
```powershell
& "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe" -u root -p -e "SELECT VERSION();"
```
It must print 8.0.16 or higher (CHECK constraints need it).

## 2. Python environment
```powershell
cd path\to\fyp\database
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
If activation is blocked: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, then try again.

## 3. Connection settings
```powershell
copy .env.example .env
notepad .env        # put your MySQL root password in DB_PASSWORD
```

## 4. Create the database and seed it
```powershell
python seed.py
```
This DROPS and recreates `fyp_db`, so it is safe to run again at any time. It prints the row count of every table.
To load the schema only (empty tables): open `schema.sql` in MySQL Workbench and run it (lightning icon).

## 5. Verify
```powershell
python run_checks.py
```
Expected last line: `119/119 passed`. Each `FAIL` prints the offending rows.
You can also paste any block of `checks.sql` into Workbench.

## 6. Export a dump to share with the team
Use `--result-file`. Do NOT use `>` in PowerShell, because it saves the file as UTF-16 and breaks the import.
```powershell
& "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqldump.exe" -u root -p --single-transaction --routines --result-file=fyp_db_dump.sql fyp_db
```
Import on another machine:
```powershell
& "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe" -u root -p -e "CREATE DATABASE IF NOT EXISTS fyp_db"
cmd /c "mysql -u root -p fyp_db < fyp_db_dump.sql"
```

## Demo logins (password for all: `Password123!`)
| Role | Email |
|---|---|
| Coordinator | coordinator@fyp.test |
| Supervisor | supervisor1@fyp.test ... supervisor8@fyp.test |
| Panel member (also a supervisor) | supervisor1 / supervisor2 / supervisor3 |
| Panel member (panel only) | panel1@fyp.test ... panel3@fyp.test |
| Industry partner | industry1@fyp.test ... industry4@fyp.test |
| Student | student01@fyp.test ... student40@fyp.test |

## Where the scenarios live
| Scenario | Where |
|---|---|
| Rejected once, then accepted | FYP-F23-01 (scope too broad), FYP-F23-04 |
| Rejected twice, deferral, re-registration | FYP-F23-02 (students 12-14 re-join FYP-F24-02) |
| Supervisor request rejected, then accepted | FYP-F23-05 |
| Student switched groups | student30 (FYP-F23-07 to FYP-F23-08) |
| 82.5% similarity + 3-year lock; 74.5% just under the flag | FYP-F23-04 (first proposal); FYP-F23-07 |
| Turnitin fail then pass | FYP-F23-01 (FYP-I report), FYP-F23-06 (industrial proposal) |
| Late / missing milestone | FYP-F23-06 late SRS; FYP-F23-05 missing mid report |
| Group fails FYP-I | FYP-F23-03 |
| Both phases done + marksheets | FYP-F22-01, FYP-F22-02 |
| Student short of credit hours | student38, student39 |
| Unverified transcript | student40 |
