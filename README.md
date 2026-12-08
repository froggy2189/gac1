# G.A.C. — Group Accountability Check (Django)

A student group-project accountability platform. Built with Django, using server-rendered templates (no separate frontend/API split).

## Current build

- Landing page (logo-only hero, no mockup widget)
- Signup with Gmail email verification � new accounts start inactive and must be verified before login
- Login with Django's built-in auth (custom `User` model using school email as the username field)
- Sessions expire when the browser closes (4-hour hard backstop either way) — closing and reopening the browser no longer keeps you logged in indefinitely
- Dashboard: live stats, project progress ring, assigned tasks, upcoming deadlines, recent activity
- Projects list: view your projects, create a new project (generates a join code), join a project by code
- **Task board**: per-project kanban view (To Do / In Progress / Completed columns), create new tasks, assign to project members, set priority and due date
- **Task detail page**: full task info, update status/progress (slider), record contributions with hours logged, full contribution history
- Django admin panel for managing all data directly (`/admin/`)

Not built yet: activity timeline page, members list, reports dashboard, profile settings.

## Setup

Requires **Python 3.10+**.

```bash
python -m venv venv
# Windows:
venv\Scripts\activate
# Mac/Linux:
source venv/bin/activate

pip install -r requirements.txt

# Configure GMAIL_USER and GMAIL_APP_PASSWORD in the ignored .env file below

python manage.py migrate
python manage.py seed          # creates + seeds demo data
python manage.py runserver     # runs on http://localhost:8000
```

Open `http://localhost:8000` in your browser.

Re-run `python manage.py seed` any time to reset the database back to the seed state (it wipes and reseeds everything).

## Demo accounts

All seeded accounts use the password `password123` and are pre-verified (no email step needed for these):

| Email | Name |
|---|---|
| alex.mercer@university.edu | Alex Mercer |
| sarah.chen@university.edu | Sarah Chen |
| david.kim@university.edu | David Kim |
| marcus.nunez@university.edu | Marcus Nunez |
| your.rival@university.edu | Your Rival |

## Testing the email verification flow

1. Sign up with a new email at `/signup/`.
2. You'll land on a "Check your email" page — the account is **not active yet**.
3. Look at the terminal where `runserver` is running — the verification email prints there as plain text, including the full link (`http://127.0.0.1:8000/verify/<token>/`).
4. Copy that link into your browser. It activates the account, logs you in, and takes you to the dashboard.
5. Trying to log in before clicking the link shows "Please verify your email before logging in" instead of a generic wrong-password error.

## Admin access

To log into `/admin/`, create a superuser:

```bash
python manage.py createsuperuser
```

It asks for email, full name, and password (not a separate "username" — this project uses email as the login field). Superusers are automatically active and verified.

## Project structure

```
config/
  settings.py        # Django settings: custom user model, templates, static files, sessions, email
  urls.py             # root URL conf (admin/ + core app)
core/
  models.py           # User, EmailVerificationToken, Project, ProjectMember, Task, Contribution, ActivityLog
  forms.py            # Signup/Login/CreateProject/JoinProject/CreateTask/UpdateProgress/RecordContribution
  views.py            # landing, signup, verify_email, login, logout, dashboard, projects, task_board, task_detail
  urls.py             # app URL conf
  admin.py            # Django admin registration
  management/commands/seed.py   # demo data seed command
  templates/core/
    base.html, _app_shell_start.html, _app_shell_end.html
    landing.html, login.html, signup.html, check_email.html, verify_result.html
    dashboard.html, projects.html, task_board.html, task_detail.html
  static/core/
    css/base.css       # shared design system (purple theme, components)
    js/icons.js         # shared SVG icon set (no emoji anywhere in the app)
    assets/             # logo-large.png, logo-small.png
manage.py
requirements.txt
```

## Notes

- `db.sqlite3` is Django's default local database file (gitignored). Delete it and re-run `migrate` + `seed` for a totally clean slate.
- `SECRET_KEY` in `config/settings.py` is a placeholder, fine for local dev, not for real deployment.
- Access control: task boards and task detail pages check project membership — a user who isn't a member of a project gets a 404, not an error page or a silent redirect.
- The task board's "New Task" assignee dropdown is scoped to members of that specific project only.
# Gmail verification email setup

Signup verification uses Gmail SMTP. Add these settings to the ignored `.env`
file in the project root, then restart the Django server:

```text
GMAIL_USER=your-address@gmail.com
GMAIL_APP_PASSWORD=your-16-character-google-app-password
```

Use a Google App Password, not your normal Gmail password. App Passwords
require 2-Step Verification on the Google account. Create one at
https://myaccount.google.com/apppasswords. If Gmail is not configured, signup
will show an error instead of claiming that a verification email was sent.


## Local environment configuration

Copy `.env.example` to `.env` before running locally, then fill in your Gmail App Password and a unique `DJANGO_SECRET_KEY`. The `.env` file is ignored by Git and must never be committed. Set `DJANGO_DEBUG=0` and configure `DJANGO_ALLOWED_HOSTS` for a deployment.