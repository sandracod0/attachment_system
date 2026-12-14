# Sending real emails from DAMS (Gmail)

DAMS sends emails when an account is created (username plus a link to set a password),
when someone clicks "Forgot your password?", and for notifications.

**By default, nothing is actually sent.** The `.env` setting
`EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend` makes Django **print** each
email in the terminal running `python manage.py runserver`. This is deliberate for
development: you can read every email without spamming anyone. The "Login details" page
after creating an account says *"Printed in terminal"* while this mode is on.

To deliver real emails, connect DAMS to a mail account. Gmail is the easiest.

> Use a separate Gmail account for the project (for example `dams.project.demo@gmail.com`)
> rather than your personal one. Gmail allows roughly 500 emails a day, which is plenty for a
> project.

---

## Step 1: Turn on 2-Step Verification in Google

Google only gives "App passwords" to accounts with 2-Step Verification.

1. Sign in to the Gmail account at https://myaccount.google.com
2. Go to **Security** → **2-Step Verification** → follow the steps to turn it on
   (usually by confirming a phone number).

## Step 2: Create an App password

1. Go to https://myaccount.google.com/apppasswords
   (or search for "App passwords" in your Google Account).
2. Type a name such as `DAMS` and click **Create**.
3. Google shows a **16-letter password**, such as `abcd efgh ijkl mnop`. **Copy it now**: it is
   shown only once.

This App password is **not** your normal Gmail password. Only DAMS uses it, and you can delete it
at any time from the same page.

## Step 3: Put the settings in `.env`

Open `.env` in VS Code (in the project folder, next to `manage.py`) and change the email lines to:

```
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=dams.project.demo@gmail.com
EMAIL_HOST_PASSWORD=abcdefghijklmnop
DEFAULT_FROM_EMAIL=DAMS <dams.project.demo@gmail.com>
```

- Use **your** Gmail address in `EMAIL_HOST_USER` and `DEFAULT_FROM_EMAIL`.
- Paste the App password into `EMAIL_HOST_PASSWORD` **without the spaces**.
- Save with **Ctrl+S**.

> **Never** put this password in GitHub. `.env` is listed in `.gitignore`, so it stays on your
> laptop. Do not copy it into any other file.

## Step 4: Restart the server

The settings are read when the server starts. In the terminal running the server, press
**Ctrl+C**, then:

```powershell
python manage.py runserver
```

## Step 5: Send a test email

Open a **second** terminal (Terminal → New Terminal), activate the virtual environment, and send a
test email to any address you can check:

```powershell
.venv\Scripts\activate
```
```powershell
python manage.py sendtestemail your.personal.address@gmail.com
```

`sendtestemail` is built into Django. If it prints nothing and the email arrives (check **Spam**
too), email works.

## Step 6: Try it in DAMS

1. Log in as `admin` → **Users** → **New user**, and use an email address you can open.
2. The "Login details" page should show **Sent** in the *Welcome email* column.
3. Open the email and click the link to set a password.

**About the link:** it uses `SITE_URL` from `.env` (default `http://127.0.0.1:8000`). That address
only works **on the laptop running the server**, so open the email on the same laptop. Once DAMS
is hosted online, set `SITE_URL` to the real address, e.g. `SITE_URL=https://dams.example.ac.ke`.

---

## If it does not work

| What you see | Cause and fix |
|---|---|
| Login details page says **Printed in terminal** | `EMAIL_BACKEND` is still the console backend, or the server was not restarted after editing `.env` |
| `SMTPAuthenticationError: Username and Password not accepted` | You used your normal Gmail password. Use the 16-letter **App password** (Step 2), without spaces |
| "App passwords" page says the setting is not available | 2-Step Verification is off (Step 1), or the account is a school/work account where the administrator has blocked App passwords; use a personal Gmail account |
| Login details page says **Failed**, or `sendtestemail` waits and then shows a timeout | Your network blocks port 587 (some campus or office Wi-Fi does). Try another network, such as a phone hotspot |
| Email arrives in **Spam** | Normal for a new sender. Mark it "Not spam"; for real use, send from the university's own mail server |
| The link in the email does not open | You opened it on another device. `SITE_URL` is `127.0.0.1`, which only works on the laptop running the server (see Step 6) |
| Still stuck | Look at the terminal running `runserver`: the full error is printed there ("Could not send welcome email…") |

To go back to printing emails in the terminal, set
`EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend` and restart the server.
