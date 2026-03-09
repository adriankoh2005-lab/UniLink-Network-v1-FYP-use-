# Unilimk Network v1 (FYP Use)

Unilimk Network v1 is a Django full-stack Final Year Project app for campus event discovery, RSVP tracking, organizer workflows, admin control, friends/chat, and guided AI helper support.

## Features
- Role-aware access (`student`, `organizer`, `admin`, `test`)
- Responsive UI with persistent dark/light theme
- Event feed with search + filters (keyword, tags, organizer, start/end date)
- Event detail with RSVP/cancel rules
- Organizer event management with Edit Mode + Save-only commit flow
- Organizer check-in center (check-in allowed only during event time window)
- Organizer participants page and event check list page
- Admin panel for user/event management and secure user creation
- Engagement Credits tracking with yearly progress
- Friends and chat merged flow (chat actions include edit, delete for me, delete for everyone)
- AI Helper with guided options and role-aware suggestions
- Right-rail mini calendar with month/year picker and involvement details

## Tech Stack
- Python 3.14
- Django 6
- SQLite (default local database)
- Django Templates + custom CSS + vanilla JS

## Quick Start
1. Open terminal in `C:\Users\USER\Documents\FYP`
2. Create venv (if needed):
   ```powershell
   python -m venv .venv
   ```
3. Activate:
   ```powershell
   .\.venv\Scripts\Activate.ps1
   ```
4. Install dependencies:
   ```powershell
   python -m pip install -r requirements.txt
   ```
5. Migrate:
   ```powershell
   python manage.py migrate
   ```
6. Optional demo data:
   ```powershell
   python manage.py seed_demo
   ```
7. Run server:
   ```powershell
   python manage.py runserver
   ```

## Main Routes
- `/` Home
- `/events/` Event feed
- `/events/<slug>/` Event detail
- `/friends/` Friends + chat page
- `/chats/` Legacy route redirected to Friends
- `/calendar/` Calendar page
- `/dashboard/` User dashboard
- `/student-portal/` Student workspace
- `/organizer-portal/` Organizer workspace
- `/organizer/dashboard/` Organizer dashboard
- `/organizer/check-in/` Check-in center
- `/organizer/participants/` Participants management
- `/organizer/event-checklist/` Checked-in list by event
- `/admin-panel/` App admin panel
- `/help/` Help center
- `/ai-helper/` AI helper page
- `/register/` Sign up
- `/login/` Login

## Tests
Run all tests:
```powershell
python manage.py test
```

## Data Cleanup
Run cleanup command:
```powershell
python manage.py cleanup_app_data
```

Default cleanup behavior:
- Chat messages older than 180 days are deleted
- Chat history is capped at 300 messages per user pair
- Read notifications older than 60 days are deleted
- Handled friend requests older than 90 days are deleted

Override example:
```powershell
python manage.py cleanup_app_data --chat-days 120 --chat-max-per-pair 250 --notification-days 45 --friend-request-days 60
```

## Code Structure
Views are split by domain:
- `events/views_public.py`
- `events/views_chat.py`
- `events/views_management.py`
- `events/views_ai.py`
- `events/views_access.py`

