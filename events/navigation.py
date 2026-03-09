from django.urls import reverse


# Keep this list updated whenever a new sidebar-level page is introduced.
# Order is fixed and intentionally ranked from most used to least used.
SIDEBAR_NAV_ITEMS = [
    {
        "key": "home",
        "label": "Home",
        "url_name": "home",
        "auth_required": None,
        "organizer_only": False,
        "can_hide": False,
        "active_exact": ["/"],
        "active_prefixes": [],
    },
    {
        "key": "events",
        "label": "Events",
        "url_name": "event_list",
        "auth_required": None,
        "organizer_only": False,
        "admin_only": False,
        "can_hide": True,
        "active_exact": [],
        "active_prefixes": ["/events/"],
    },
    {
        "key": "student_portal",
        "label": "Student Portal",
        "url_name": "student_portal",
        "auth_required": True,
        "organizer_only": False,
        "admin_only": False,
        "student_only": True,
        "can_hide": True,
        "active_exact": [],
        "active_prefixes": ["/student-portal/"],
    },
    {
        "key": "dashboard",
        "label": "Dashboard",
        "url_name": "dashboard",
        "auth_required": True,
        "organizer_only": False,
        "admin_only": False,
        "can_hide": False,
        "active_exact": [],
        "active_prefixes": ["/dashboard/"],
    },
    {
        "key": "calendar",
        "label": "Calendar",
        "url_name": "calendar",
        "auth_required": True,
        "organizer_only": False,
        "admin_only": False,
        "can_hide": True,
        "active_exact": [],
        "active_prefixes": ["/calendar/"],
    },
    {
        "key": "friends",
        "label": "Friends",
        "url_name": "friends",
        "auth_required": True,
        "organizer_only": False,
        "admin_only": False,
        "can_hide": True,
        "active_exact": [],
        "active_prefixes": ["/friends/", "/chats/"],
    },
    {
        "key": "my_rsvps",
        "label": "My RSVPs",
        "url_name": "my_rsvps",
        "auth_required": True,
        "organizer_only": False,
        "admin_only": False,
        "can_hide": True,
        "active_exact": [],
        "active_prefixes": ["/my-rsvps/"],
    },
    {
        "key": "organizer_portal",
        "label": "Organizer Portal",
        "url_name": "organizer_portal",
        "auth_required": True,
        "organizer_only": True,
        "admin_only": False,
        "can_hide": True,
        "active_exact": [],
        "active_prefixes": ["/organizer-portal/"],
    },
    {
        "key": "notifications",
        "label": "Notifications",
        "url_name": "notifications",
        "auth_required": True,
        "organizer_only": False,
        "admin_only": False,
        "can_hide": True,
        "active_exact": [],
        "active_prefixes": ["/notifications/"],
    },
    {
        "key": "profile",
        "label": "Profile",
        "url_name": "profile",
        "auth_required": True,
        "organizer_only": False,
        "admin_only": False,
        "can_hide": False,
        "active_exact": [],
        "active_prefixes": ["/profile/"],
    },
    {
        "key": "settings",
        "label": "Settings",
        "url_name": "settings",
        "auth_required": True,
        "organizer_only": False,
        "admin_only": False,
        "can_hide": True,
        "active_exact": [],
        "active_prefixes": ["/settings/"],
    },
    {
        "key": "help",
        "label": "Help",
        "url_name": "help_page",
        "auth_required": None,
        "organizer_only": False,
        "admin_only": False,
        "can_hide": True,
        "active_exact": [],
        "active_prefixes": ["/help/"],
    },
    {
        "key": "ai_helper",
        "label": "AI Helper",
        "url_name": "ai_helper_page",
        "auth_required": None,
        "organizer_only": False,
        "admin_only": False,
        "can_hide": True,
        "active_exact": [],
        "active_prefixes": ["/ai-helper/"],
    },
    {
        "key": "organizer_dashboard",
        "label": "Organizer Dashboard",
        "url_name": "organizer_dashboard",
        "auth_required": True,
        "organizer_only": True,
        "admin_only": False,
        "can_hide": True,
        "active_exact": [],
        "active_prefixes": ["/organizer/dashboard/"],
    },
    {
        "key": "checkin_center",
        "label": "Check-In",
        "url_name": "checkin_center",
        "auth_required": True,
        "organizer_only": True,
        "admin_only": False,
        "can_hide": True,
        "active_exact": [],
        "active_prefixes": ["/organizer/check-in/"],
    },
    {
        "key": "organizer_participants",
        "label": "Participants",
        "url_name": "organizer_participants",
        "auth_required": True,
        "organizer_only": False,
        "admin_only": False,
        "organizer_admin_only": True,
        "can_hide": True,
        "active_exact": [],
        "active_prefixes": ["/organizer/participants/"],
    },
    {
        "key": "organizer_event_checklist",
        "label": "Event Check List",
        "url_name": "organizer_event_checklist",
        "auth_required": True,
        "organizer_only": True,
        "admin_only": False,
        "can_hide": True,
        "active_exact": [],
        "active_prefixes": ["/organizer/event-checklist/"],
    },
    {
        "key": "admin_panel",
        "label": "Admin Panel",
        "url_name": "admin_panel",
        "auth_required": True,
        "organizer_only": False,
        "admin_only": True,
        "can_hide": True,
        "active_exact": [],
        "active_prefixes": ["/admin-panel/"],
    },
    {
        "key": "login",
        "label": "Login",
        "url_name": "login",
        "auth_required": False,
        "organizer_only": False,
        "admin_only": False,
        "can_hide": False,
        "active_exact": [],
        "active_prefixes": ["/login/"],
    },
    {
        "key": "register",
        "label": "Sign Up",
        "url_name": "register",
        "auth_required": False,
        "organizer_only": False,
        "admin_only": False,
        "can_hide": False,
        "active_exact": [],
        "active_prefixes": ["/register/"],
    },
]


def user_is_organizer(user):
    if not user.is_authenticated:
        return False
    profile = getattr(user, "profile", None)
    if user.is_superuser:
        return True
    return bool(profile and profile.role in {profile.Role.ORGANIZER, profile.Role.TEST})


def user_is_admin(user):
    if not user.is_authenticated:
        return False
    profile = getattr(user, "profile", None)
    if user.is_superuser:
        return True
    return bool(profile and profile.role in {profile.Role.ADMIN, profile.Role.TEST})


def user_is_student_or_admin(user):
    if not user.is_authenticated:
        return False
    profile = getattr(user, "profile", None)
    if user.is_superuser:
        return True
    return bool(profile and profile.role in {profile.Role.STUDENT, profile.Role.TEST})


def item_is_available(item, user, is_organizer, is_admin, is_student):
    if item["auth_required"] is True and not user.is_authenticated:
        return False
    if item["auth_required"] is False and user.is_authenticated:
        return False
    if item.get("organizer_admin_only") and not (is_organizer or is_admin):
        return False
    if item["organizer_only"] and not is_organizer:
        return False
    if item.get("student_only") and not is_student:
        return False
    if item.get("admin_only") and not is_admin:
        return False
    return True


def is_active(path, item):
    if path in item["active_exact"]:
        return True
    return any(path.startswith(prefix) for prefix in item["active_prefixes"])


def get_sidebar_items(request, unread_notifications=0):
    user = request.user
    is_organizer = user_is_organizer(user)
    is_admin = user_is_admin(user)
    is_student = user_is_student_or_admin(user)
    hidden_keys = set(getattr(getattr(user, "profile", None), "sidebar_hidden_keys", []) or [])
    items = []

    for item in SIDEBAR_NAV_ITEMS:
        if not item_is_available(item, user, is_organizer, is_admin, is_student):
            continue
        if item["can_hide"] and item["key"] in hidden_keys:
            continue

        label = item["label"]
        if item["key"] == "notifications" and unread_notifications:
            label = f"{label} ({unread_notifications})"

        items.append(
            {
                "key": item["key"],
                "label": label,
                "url": reverse(item["url_name"]),
                "is_active": is_active(request.path, item),
            }
        )
    return items


def get_editable_sidebar_items(user):
    if not user.is_authenticated:
        return []
    is_organizer = user_is_organizer(user)
    is_admin = user_is_admin(user)
    is_student = user_is_student_or_admin(user)
    editable = []
    for item in SIDEBAR_NAV_ITEMS:
        if not item["can_hide"]:
            continue
        if not item_is_available(item, user, is_organizer, is_admin, is_student):
            continue
        editable.append({"key": item["key"], "label": item["label"]})
    return editable
