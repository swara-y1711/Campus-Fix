# CampusFix – Smart Campus Issue Reporting and Management System

[![Django](https://img.shields.io/badge/Django-6.1.4-092E20?logo=django)](https://www.djangoproject.com/)
[![Python](https://img.shields.io/badge/Python-3-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Database](https://img.shields.io/badge/Database-SQLite-003B57?logo=sqlite&logoColor=white)](https://www.sqlite.org/)

## Table of Contents

- [Project Overview](#project-overview)
- [Key Features](#key-features)
- [Technology Stack](#technology-stack)
- [Application Screenshots](#application-screenshots)
- [Project Structure](#project-structure)
- [Installation and Setup](#installation-and-setup)
- [Database](#database)
- [Security](#security)
- [Future Enhancements](#future-enhancements)
- [Author](#author)

## Project Overview

CampusFix is a Django web application for reporting and managing campus issues. Students can submit complaints, follow their status, and view administrator updates. Administrators can review reports, monitor issue totals, and record status changes and resolution remarks.

## Key Features

### Student

- Register for a student account and sign in with an email address or phone number.
- View a personalized dashboard with complaint totals by status and recent reports.
- Submit campus complaints with a category, location, priority, description, and optional image.
- Receive a unique ticket ID for each complaint.
- View a personal issue list and track each complaint's status.
- Open complaint details, attached images, resolution remarks, and recorded status history.

### Administrator

- Sign in through the administrator login.
- View an admin dashboard with total, pending, in-progress, and resolved complaint counts.
- View all complaints and search by ticket ID or student name; filter by status.
- Manage complaints by changing status and adding resolution remarks.
- Review recorded status and remarks updates in a complaint's history.

## Technology Stack

- **Python**
- **Django 6.1.4**
- **SQLite** through Django's ORM
- **HTML5** and **CSS3**
- **Bootstrap 5**-based UI components through Tabler Core
- **Tabler Core** for the dashboard interface
- **Pillow** for image upload handling and validation

Tabler Core's CSS and JavaScript are loaded from a CDN. Pillow is listed in `requirements.txt`; complaint images accept JPG, JPEG, or PNG files up to 10 MB.

## Application Screenshots

Screenshot images are not present in the current project checkout. Add them to `screenshots/` using the filenames below to replace these placeholders.

| Screen | Screenshot placeholder |
| --- | --- |
| Student Login | `screenshots/student-login.png` |
| Student Registration | `screenshots/student-registration.png` |
| Student Dashboard | `screenshots/student-dashboard.png` |
| Report Issue | `screenshots/report-issue.png` |
| My Issues | `screenshots/my-issues.png` |
| Issue Details | `screenshots/issue-details.png` |
| Admin Login | `screenshots/admin-login.png` |
| Admin Dashboard | `screenshots/admin-dashboard.png` |
| Admin Issue Management | `screenshots/admin-issue-management.png` |

## Project Structure

```text
CampusFix/
├── campusfix/                   # Django project configuration and entry points
│   ├── settings.py              # Installed apps, middleware, database, and settings
│   ├── urls.py                  # Root routes and authentication routes
│   ├── asgi.py
│   └── wsgi.py
├── reports/                     # Issue reporting application
│   ├── migrations/              # Database schema migrations
│   ├── admin.py
│   ├── backends.py              # Email/phone authentication backend
│   ├── forms.py                 # Registration, login, and issue forms
│   ├── models.py                # Issue, IssueUpdate, and StudentProfile models
│   ├── tests.py
│   ├── urls.py
│   ├── utils.py
│   └── views.py                 # Student and administrator views
├── templates/
│   ├── admin/                   # Administrator dashboard and issue management
│   ├── registration/            # Login and account registration pages
│   ├── student/                 # Student dashboard and issue pages
│   └── base.html
├── static/
│   └── css/
│       └── custom.css           # Application-specific styles
├── media/                       # Uploaded issue images (local runtime data)
├── manage.py                    # Django management command entry point
├── requirements.txt             # Python dependencies
├── .gitignore                   # Excludes local environments, uploads, and databases
└── README.md
```

The local `db.sqlite3` database and virtual environment are not source files and are excluded by `.gitignore`. The `screenshots/` directory has not yet been added; see the placeholders above.

## Installation and Setup

### Prerequisites

- Python compatible with Django 6.1.4
- Git

In Windows PowerShell, clone the repository and create a virtual environment. Replace the clone URL placeholder with your repository's URL:

```powershell
git clone YOUR_GITHUB_REPOSITORY_URL
cd CampusFix
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Open **http://127.0.0.1:8000/** in a browser. The root route displays the sign-in choice; student registration is available at **http://127.0.0.1:8000/register/**.

For initial local administrator setup, visit **http://127.0.0.1:8000/admin-register/** when no active staff account exists. If `CAMPUSFIX_ADMIN_SETUP_KEY` is configured, the registration form also requires that setup key. Administrator sign-in is available from the login choice or at **http://127.0.0.1:8000/accounts/login/admin/**.

## Database

CampusFix uses Django's ORM to read and write its `Issue`, `IssueUpdate`, and `StudentProfile` records. The configured database is SQLite, stored locally in `db.sqlite3`. Django migrations in `reports/migrations/` define and update the application schema.

Apply migrations after installing dependencies and whenever the project adds or changes database models:

```powershell
python manage.py migrate
```

The local database may contain user-submitted information. It is ignored by Git and should not be published or shared.

## Security

- Student pages require authentication, and student issue queries are scoped to the signed-in user.
- Administrator management views require an active staff account. Django's authentication, session, CSRF, and password-validation facilities are configured.
- The optional `CAMPUSFIX_ADMIN_SETUP_KEY` environment variable can protect the initial administrator registration.
- `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, and `DATABASE_URL` can be configured through environment variables. A local-only fallback secret is used while debugging; production startup requires `SECRET_KEY`.
- `DEBUG` defaults to `True` for local development and is forced off when Render's `RENDER_EXTERNAL_HOSTNAME` is present. That hostname is also added to allowed hosts and trusted HTTPS origins.
- A demo administrator can be configured with `CAMPUSFIX_DEMO_ADMIN_USERNAME` and `CAMPUSFIX_DEMO_ADMIN_PASSWORD`. After those credentials are verified, CampusFix creates or uses a dedicated non-superuser staff account with an unusable database password; the environment credentials remain the only demo-login credential source. Do not reuse these demo credentials for other accounts.
- Production static files are collected into `staticfiles/` and served through WhiteNoise. Uploaded complaint images currently use Django's local `media/` storage; configure durable object storage or a persistent volume before relying on uploads in production.

## Future Enhancements

- Add email notifications for complaint submission and status changes.
- Add advanced analytics and reporting for issue trends.
- Configure durable production storage for uploaded complaint images and continue improving deployment operations and analytics.

## Author

- **Name:** Swara
- **GitHub:** https://github.com/swara-y1711
