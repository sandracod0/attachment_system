# Step-by-step setup on a Windows laptop

Follow the parts in order. Type the commands in the **VS Code terminal** (PowerShell) unless a
step says otherwise. Lines starting with `#` are comments, not commands.

---

## Part A: Install the tools (once)

### A1. Python 3.12
1. Go to https://www.python.org/downloads/windows/ and download the **Windows installer (64-bit)**
   for the latest **Python 3.12.x**.
2. Run it. On the first screen **tick "Add python.exe to PATH"**, then click **Install Now**.
3. Check it: open **PowerShell** (Start menu → type "PowerShell") and run:
   ```powershell
   py -3.12 --version
   ```
   You should see `Python 3.12.x`.

### A2. Git
1. Download from https://git-scm.com/download/win and install with the default options.
2. Check it: `git --version`
3. Tell Git who you are (use your own name and the email on your GitHub account):
   ```powershell
   git config --global user.name "Your Name"
   git config --global user.email "you@example.com"
   ```

### A3. VS Code
1. Download from https://code.visualstudio.com and install. Tick **"Add 'Open with Code' action"**
   and **"Add to PATH"**.
2. Open VS Code → Extensions (Ctrl+Shift+X) → install:
   - **Python** (by Microsoft)
   - **Django** (by Baptiste Darthenay), for template highlighting (optional)

### A4. MySQL 8
1. Download **MySQL Installer for Windows** from https://dev.mysql.com/downloads/installer/
   (the larger "full" file is easiest). You can skip the Oracle login with "No thanks, just
   start my download".
2. Choose **Custom** and select **MySQL Server 8.x** and **MySQL Workbench**.
3. Keep the default port **3306**. Set a **root password** and write it down.
4. Leave "Start the MySQL Server at System Startup" ticked.

> Short on time? You can skip MySQL and use SQLite (see C3, Option B). Install MySQL before
> your panel, though, because the brief requires it.

---

## Part B: Put the project on your laptop

1. Download `attachment_system.zip` from the chat.
2. Create a folder such as `C:\Projects` and move the ZIP there.
3. Right-click the ZIP → **Extract All…** → extract to `C:\Projects`.
   You should now have `C:\Projects\attachment_system\manage.py`.
   (If you get `attachment_system\attachment_system\manage.py`, move the inner folder up one level.)
4. Open VS Code → **File → Open Folder…** → choose `C:\Projects\attachment_system` →
   click **Yes, I trust the authors**.
5. Open the terminal: **Terminal → New Terminal** (or Ctrl+`).

---

## Part C: Configure the project

### C1. Create the virtual environment
```powershell
py -3.12 -m venv .venv
.venv\Scripts\activate
```
Your prompt now starts with `(.venv)`. **Every time** you open a new terminal, run
`.venv\Scripts\activate` again.

> **Error "running scripts is disabled on this system"?** Run this once, then try again:
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` (answer **Y**).

Tell VS Code to use it: **Ctrl+Shift+P → "Python: Select Interpreter" → pick the one with `.venv`**.

### C2. Install the packages
```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```
> **`mysqlclient` fails to install?** Make sure you installed the **64-bit** Python 3.12.
> If it still fails, use SQLite for now (Option B below): run
> `pip install "Django>=5.2,<5.3" django-environ django-axes` and carry on.

### C3. Create your `.env` file
```powershell
copy .env.example .env
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```
Open `.env` in VS Code and paste the printed key after `SECRET_KEY=`. Keep `DEBUG=True` on your
laptop: with `DEBUG=False`, the development server does not load the CSS and JavaScript.

**Option A: MySQL (recommended).**
1. Open **MySQL Workbench** → click the **Local instance** → log in with your root password.
2. Paste this into the query window, change the password, and click the ⚡ (Execute) button:
   ```sql
   CREATE DATABASE attachment_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   CREATE USER 'attachment_user'@'localhost' IDENTIFIED BY 'Choose-A-Strong-Password1';
   GRANT ALL PRIVILEGES ON attachment_db.* TO 'attachment_user'@'localhost';
   GRANT ALL PRIVILEGES ON test_attachment_db.* TO 'attachment_user'@'localhost';
   FLUSH PRIVILEGES;
   ```
   (The second GRANT lets Django create a temporary database when you run the tests.)
3. In `.env` set:
   ```
   DB_ENGINE=mysql
   DB_NAME=attachment_db
   DB_USER=attachment_user
   DB_PASSWORD=Choose-A-Strong-Password1
   DB_HOST=localhost
   DB_PORT=3306
   ```

**Option B: SQLite (quick start).** In `.env` set `DB_ENGINE=sqlite`. Nothing else is needed.

> **Emails while testing:** "set your password" and "reset your password" emails are printed in the
> terminal where `runserver` is running. Copy the link from there into your browser.

### C4. Create the tables and the demo data
```powershell
python manage.py migrate
python manage.py seed_demo
```
`migrate` creates every table, plus the placeholder assessment criteria. `seed_demo` adds
synthetic users, organisations, applications, logbooks and assessments. To add your own
administrator account as well:
```powershell
python manage.py createsuperuser
```

---

## Part D: Run it and test it

### D1. Start the server
```powershell
python manage.py runserver
```
Open **http://127.0.0.1:8000** in your browser: you see the DAMS landing page. Click **Login**, then sign in as `admin`, `coordinator`, `dr.kamau`,
`isup.wanjiru` or `s13-10001-22`, all with password `DemoPass#2026`.
Emails (new accounts, notifications) appear **in this terminal**. To send real emails instead, see `docs/EMAIL_SETUP.md`. Stop the server with **Ctrl+C**.

### D2. Run the tests
```powershell
python manage.py test
```
Expected result: `Ran 148 tests … OK`. Tests take longer on MySQL than on SQLite. That is normal.

### D3. Optional: run and debug from VS Code
Create `.vscode/launch.json` (Run and Debug → "create a launch.json file" → **Python** →
**Django**). Then press **F5** to start the server with breakpoints.

---

## Part E: Put it on GitHub

The project is already linked to `https://github.com/sandracod0/attachment_system`.
```powershell
git status
git push -u origin main
```
The first time, a browser window asks you to sign in to GitHub. Approve it, and the push
continues. Afterwards, refresh the repository page on GitHub to see your files.

When you change something later:
```powershell
git add -A
git commit -m "Describe what you changed"
git push
```
(You can also use the **Source Control** panel in VS Code, Ctrl+Shift+G.)

> `.env`, `db.sqlite3`, `media/` and `.venv/` are **not** uploaded. `.gitignore` excludes them on
> purpose, because they hold secrets or local data.

---

## Part F: Common problems

| Problem | Fix |
|---|---|
| `py` is not recognised | Reinstall Python with "Add python.exe to PATH" ticked, then open a new terminal |
| `(.venv)` missing from the prompt | Run `.venv\Scripts\activate` |
| `ModuleNotFoundError: No module named 'django'` | The venv is not active (see above), or run `pip install -r requirements.txt` |
| `SECRET_KEY must be set when DEBUG is False` | `.env` is missing or not in the project folder, or `SECRET_KEY` is empty |
| `Access denied for user 'attachment_user'` | The password in `.env` does not match the one in the `CREATE USER` command |
| `Can't connect to MySQL server on 'localhost'` | Start MySQL: Start menu → **Services** → **MySQL80** → Start |
| `Unknown database 'attachment_db'` | Run the `CREATE DATABASE` command again in Workbench |
| Tests fail with "permission denied to create database" | Run the second `GRANT … test_attachment_db` line |
| Page has no styling | Set `DEBUG=True` in `.env` and restart the server |
| "Too many failed attempts" while testing | Wait 15 minutes, or run `python manage.py axes_reset` |
| Port 8000 already in use | `python manage.py runserver 8080`, then open http://127.0.0.1:8080 |
| Want to start again with fresh demo data | SQLite: delete `db.sqlite3`. MySQL: `DROP DATABASE attachment_db;` then `CREATE DATABASE …` again. Then `migrate` and `seed_demo` |
