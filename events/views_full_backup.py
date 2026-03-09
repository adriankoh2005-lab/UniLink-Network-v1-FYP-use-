from functools import wraps
from datetime import date, datetime, timedelta
from difflib import SequenceMatcher
import json
import re

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib.sessions.models import Session
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db.models import Count, Q, Sum
from django.http import Http404, JsonResponse
from django.urls import reverse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .context_processors import get_mini_calendar_payload
from .forms import (
    CheckInForm,
    DirectMessageForm,
    EventForm,
    ProfileUpdateForm,
    AddFriendForm,
    SidebarPreferencesForm,
    SignUpForm,
    UserUpdateForm,
)
from .models import CheckIn, DirectMessage, Event, FriendRequest, Friendship, Notification, RSVP, Tag, UserProfile


HELP_PAGE_GUIDES = [
    {
        "title": "Home",
        "url_name": "home",
        "access": "Everyone",
        "intro": "Main landing workspace with highlights, quick tools and featured events.",
    },
    {
        "title": "Events",
        "url_name": "event_list",
        "access": "Everyone",
        "intro": "Full event feed with filtering by keywords, tags, organizer and date range.",
    },
    {
        "title": "Dashboard",
        "url_name": "dashboard",
        "access": "Logged-in users",
        "intro": "Personal summary for RSVPs, upcoming items, category trends and recent notifications.",
    },
    {
        "title": "Calendar",
        "url_name": "calendar",
        "access": "Logged-in users",
        "intro": "Interactive month view. Click any day to see details, involvement status and event list.",
    },
    {
        "title": "Friends",
        "url_name": "friends",
        "access": "Logged-in users",
        "intro": "Add friends by username, check status and chat from the same page.",
    },
    {
        "title": "My RSVPs",
        "url_name": "my_rsvps",
        "access": "Logged-in users",
        "intro": "Track all your registrations, status changes and check-in records in one table.",
    },
    {
        "title": "Notifications",
        "url_name": "notifications",
        "access": "Logged-in users",
        "intro": "System updates for RSVP actions, check-ins and event-related alerts.",
    },
    {
        "title": "Profile",
        "url_name": "profile",
        "access": "Logged-in users",
        "intro": "Update username, full name, email and department information.",
    },
    {
        "title": "Settings",
        "url_name": "settings",
        "access": "Logged-in users",
        "intro": "Theme preferences and account shortcuts.",
    },
    {
        "title": "Student Portal",
        "url_name": "student_portal",
        "access": "Student and Test roles",
        "intro": "Student-focused view for discovering events and managing participation.",
    },
    {
        "title": "Organizer Portal",
        "url_name": "organizer_portal",
        "access": "Organizer and Test roles",
        "intro": "Organizer workspace with Edit Mode toggle, inline update/delete and save-only commit behavior.",
    },
    {
        "title": "Organizer Dashboard",
        "url_name": "organizer_dashboard",
        "access": "Organizer and Test roles",
        "intro": "Organizer metrics overview: events, registrations and check-ins.",
    },
    {
        "title": "Check-In Center",
        "url_name": "checkin_center",
        "access": "Organizer and Test roles",
        "intro": "On-site check-in page for validating attendee codes.",
    },
    {
        "title": "Participants",
        "url_name": "organizer_participants",
        "access": "Organizer, Admin and Test roles",
        "intro": "Select an event and manage RSVP participant rows.",
    },
    {
        "title": "Event Check List",
        "url_name": "organizer_event_checklist",
        "access": "Organizer and Test roles",
        "intro": "Select an event and view its checked-in attendees in one table.",
    },
    {
        "title": "Admin Panel",
        "url_name": "admin_panel",
        "access": "Admin and Test roles",
        "intro": "Manage users/events and add new user accounts with role/department using admin-password verification.",
    },
    {
        "title": "Sidebar Preferences",
        "url_name": "sidebar_preferences",
        "access": "Logged-in users",
        "intro": "Choose which sidebar buttons are visible, while keeping required order rules.",
    },
    {
        "title": "AI Helper",
        "url_name": "ai_helper_page",
        "access": "Everyone",
        "intro": "Guided assistant with option-based navigation and action suggestions.",
    },
]

HELP_FUNCTION_GUIDES = [
    {
        "title": "Search and Filters",
        "intro": "Use keyword, tags, organizer, start date and end date filters to narrow event results quickly.",
    },
    {
        "title": "RSVP and Cancellation",
        "intro": "Register for events, cancel before check-in and view your RSVP status updates immediately.",
    },
    {
        "title": "Engagement Credits",
        "intro": "Students earn Engagement Credits after check-in. Progress widgets track annual target completion.",
    },
    {
        "title": "Check-In Time Window",
        "intro": "Check-in only works during an event's active start and end time. Before or after that the code is blocked.",
    },
    {
        "title": "Chat and Unread Alerts",
        "intro": "Friends and chat are combined in one page. Unread messages trigger notifier behavior and chat windows can stay open across pages.",
    },
    {
        "title": "Friend Requests",
        "intro": "Send friend requests with an optional message. Recipient can accept or decline from notifications or Friends page.",
    },
    {
        "title": "Chat Edit and Delete",
        "intro": "Senders can edit messages within the time window and delete for everyone. Any user can delete for me.",
    },
    {
        "title": "Mini Calendar",
        "intro": "Right-rail mini calendar supports date details and month/year selection using dropdown controls.",
    },
    {
        "title": "Mobile Menu and Tools",
        "intro": "On small screens, use Menu (left drawer) and Tools (right drawer) instead of compressed sidebars.",
    },
    {
        "title": "Theme Toggle",
        "intro": "Dark/Light mode is available from the right-side panel and Settings page and persists after restart.",
    },
    {
        "title": "Edit Mode and Save Rules",
        "intro": "For toggle-based edit pages, changes are only saved when Save is clicked; closing edit mode discards unsaved edits.",
    },
    {
        "title": "Participants Management",
        "intro": "Organizers and admins can remove selected RSVP participants in edit mode then save changes explicitly.",
    },
    {
        "title": "Admin Add User Security",
        "intro": "Adding a user requires the admin's current password and can show a confirmation prompt with 'Don't ask again'.",
    },
    {
        "title": "AI Helper Suggestions",
        "intro": "AI Helper offers guided options for each situation with back navigation to main choices.",
    },
]

AI_HELPER_INTENTS = [
    {
        "id": "events",
        "label": "Browse Events",
        "url_name": "event_list",
        "summary": "Open event feed and apply search or filters.",
        "keywords": [
            "event",
            "events",
            "browse",
            "find event",
            "search event",
            "filter",
            "tags",
            "organizer",
            "start date",
            "end date",
        ],
        "auth_required": False,
    },
    {
        "id": "rsvp",
        "label": "My RSVPs",
        "url_name": "my_rsvps",
        "summary": "View your registrations and RSVP statuses.",
        "keywords": [
            "rsvp",
            "register",
            "registration",
            "my events",
            "joined events",
            "cancel rsvp",
        ],
        "auth_required": True,
    },
    {
        "id": "notifications",
        "label": "Notifications",
        "url_name": "notifications",
        "summary": "Read RSVP and event alerts.",
        "keywords": [
            "notification",
            "notifications",
            "alerts",
            "updates",
            "inbox alerts",
        ],
        "auth_required": True,
    },
    {
        "id": "dashboard",
        "label": "Dashboard",
        "url_name": "dashboard",
        "summary": "See your event and attendance overview.",
        "keywords": [
            "dashboard",
            "overview",
            "summary",
            "stats",
            "metrics",
            "activity",
        ],
        "auth_required": True,
    },
    {
        "id": "calendar",
        "label": "Calendar",
        "url_name": "calendar",
        "summary": "Check event dates and involvement by day.",
        "keywords": [
            "calendar",
            "date",
            "schedule",
            "month",
            "day",
            "timeline",
        ],
        "auth_required": True,
    },
    {
        "id": "friends_chat",
        "label": "Friends and Chat",
        "url_name": "friends",
        "summary": "Manage friends and open chat windows.",
        "keywords": [
            "friend",
            "friends",
            "chat",
            "message",
            "dm",
            "unread",
        ],
        "auth_required": True,
    },
    {
        "id": "profile",
        "label": "Profile",
        "url_name": "profile",
        "summary": "Update username email and department.",
        "keywords": [
            "profile",
            "account",
            "email",
            "name",
            "department",
        ],
        "auth_required": True,
    },
    {
        "id": "settings",
        "label": "Settings",
        "url_name": "settings",
        "summary": "Change theme and account shortcuts.",
        "keywords": [
            "settings",
            "setting",
            "theme",
            "dark mode",
            "light mode",
            "preferences",
        ],
        "auth_required": True,
    },
    {
        "id": "student_portal",
        "label": "Student Portal",
        "url_name": "student_portal",
        "summary": "Student workspace for event discovery and participation.",
        "keywords": [
            "student",
            "student portal",
            "student workspace",
        ],
        "auth_required": True,
        "roles": [UserProfile.Role.STUDENT, UserProfile.Role.TEST],
    },
    {
        "id": "organizer_portal",
        "label": "Organizer Portal",
        "url_name": "organizer_portal",
        "summary": "Create events and edit existing records.",
        "keywords": [
            "organizer",
            "organizer portal",
            "create event",
            "edit event",
            "delete event",
            "publish event",
        ],
        "auth_required": True,
        "roles": [UserProfile.Role.ORGANIZER, UserProfile.Role.TEST],
    },
    {
        "id": "organizer_dashboard",
        "label": "Organizer Dashboard",
        "url_name": "organizer_dashboard",
        "summary": "Review organizer registrations and check-ins.",
        "keywords": [
            "organizer dashboard",
            "organizer stats",
            "registrations",
            "check in stats",
        ],
        "auth_required": True,
        "roles": [UserProfile.Role.ORGANIZER, UserProfile.Role.TEST],
    },
    {
        "id": "checkin",
        "label": "Check-In Center",
        "url_name": "checkin_center",
        "summary": "Validate attendee check-in codes quickly.",
        "keywords": [
            "checkin",
            "check in",
            "attendee code",
            "code validation",
        ],
        "auth_required": True,
        "roles": [UserProfile.Role.ORGANIZER, UserProfile.Role.TEST],
    },
    {
        "id": "participants",
        "label": "Participants",
        "url_name": "organizer_participants",
        "summary": "Select event and manage RSVP participants.",
        "keywords": [
            "participants",
            "participant list",
            "rsvp list",
            "remove participant",
        ],
        "auth_required": True,
        "roles": [UserProfile.Role.ORGANIZER, UserProfile.Role.ADMIN, UserProfile.Role.TEST],
    },
    {
        "id": "event_checklist",
        "label": "Event Check List",
        "url_name": "organizer_event_checklist",
        "summary": "Choose an event and review attendee check-in records.",
        "keywords": [
            "event checklist",
            "check list",
            "checked in list",
            "attendance list",
        ],
        "auth_required": True,
        "roles": [UserProfile.Role.ORGANIZER, UserProfile.Role.TEST],
    },
    {
        "id": "admin",
        "label": "Admin Panel",
        "url_name": "admin_panel",
        "summary": "Manage users roles and event records.",
        "keywords": [
            "admin",
            "admin panel",
            "manage users",
            "change role",
            "create user",
            "event admin",
        ],
        "auth_required": True,
        "roles": [UserProfile.Role.ADMIN, UserProfile.Role.TEST],
    },
    {
        "id": "help",
        "label": "Help Center",
        "url_name": "help_page",
        "summary": "Open full guides for features and pages.",
        "keywords": [
            "help",
            "support",
            "guide",
            "how to",
            "manual",
        ],
        "auth_required": False,
    },
]

AI_MENU_TRIGGERS = {"", "menu", "option", "options", "start", "help", "assist", "assistant", "hi", "hello"}

AI_HELPER_SCENARIOS = [
    {
        "id": "events_rsvp",
        "label": "Events and RSVP",
        "summary": "Find event pages and registration tasks.",
        "questions": [
            {"type": "faq", "faq_id": "rsvp_what"},
            {"type": "faq", "faq_id": "rsvp_change_cancel"},
            {"type": "faq", "faq_id": "rsvp_checkin_rules"},
            {"type": "faq", "faq_id": "rsvp_code"},
            {"type": "faq", "faq_id": "engagement_credits"},
            {"type": "intent", "intent_id": "rsvp"},
            {"type": "intent", "intent_id": "events"},
            {"type": "intent", "intent_id": "calendar"},
        ],
    },
    {
        "id": "account_profile",
        "label": "Account and Profile",
        "summary": "Update account details and preferences.",
        "questions": [
            {"type": "faq", "faq_id": "profile_update_fields"},
            {"type": "faq", "faq_id": "theme_save"},
            {"type": "intent", "intent_id": "profile"},
            {"type": "intent", "intent_id": "settings"},
            {"type": "intent", "intent_id": "dashboard"},
            {"type": "intent", "intent_id": "student_portal"},
            {"type": "intent", "intent_id": "notifications"},
        ],
    },
    {
        "id": "chat_social",
        "label": "Friends and Chat",
        "summary": "Manage friends and direct messages.",
        "questions": [
            {"type": "faq", "faq_id": "chat_page_merged"},
            {"type": "faq", "faq_id": "chat_unread"},
            {"type": "faq", "faq_id": "chat_multiple_windows"},
            {"type": "faq", "faq_id": "friend_request_flow"},
            {"type": "faq", "faq_id": "chat_edit_delete"},
            {"type": "intent", "intent_id": "friends_chat"},
            {"type": "intent", "intent_id": "notifications"},
            {"type": "navigate", "url_name": "friends", "label": "Open friends and chat", "description": "Manage friends and chats together."},
        ],
    },
    {
        "id": "organizer_tools",
        "label": "Organizer Tools",
        "summary": "Create events and handle check-in workflows.",
        "questions": [
            {"type": "faq", "faq_id": "organizer_edit_mode"},
            {"type": "faq", "faq_id": "organizer_create_event"},
            {"type": "faq", "faq_id": "checkin_time_window"},
            {"type": "faq", "faq_id": "participants_remove_save"},
            {"type": "intent", "intent_id": "organizer_portal"},
            {"type": "intent", "intent_id": "organizer_dashboard"},
            {"type": "intent", "intent_id": "checkin"},
            {"type": "intent", "intent_id": "participants"},
            {"type": "intent", "intent_id": "event_checklist"},
        ],
    },
    {
        "id": "admin_tools",
        "label": "Admin Tools",
        "summary": "Manage users and event records in admin panel.",
        "questions": [
            {"type": "faq", "faq_id": "admin_add_user"},
            {"type": "faq", "faq_id": "admin_edit_save"},
            {"type": "faq", "faq_id": "admin_delete_user"},
            {"type": "intent", "intent_id": "admin"},
            {"type": "intent", "intent_id": "help"},
        ],
    },
    {
        "id": "help_support",
        "label": "Help and Support",
        "summary": "Read usage guides for all pages.",
        "questions": [
            {"type": "faq", "faq_id": "where_to_start"},
            {"type": "intent", "intent_id": "help"},
            {"type": "intent", "intent_id": "events"},
            {"type": "intent", "intent_id": "dashboard"},
            {"type": "menu", "label": "Show all situation options"},
        ],
    },
]

AI_HELPER_FAQS = [
    {
        "id": "rsvp_what",
        "label": "What is RSVP?",
        "answer": "RSVP means registering your attendance for an event. In this app RSVP confirms your slot for that event.",
        "followups": [
            {"type": "faq", "faq_id": "rsvp_change_cancel"},
            {"type": "faq", "faq_id": "rsvp_checkin_rules"},
            {"type": "intent", "intent_id": "rsvp"},
        ],
    },
    {
        "id": "rsvp_change_cancel",
        "label": "Can I change or cancel RSVP?",
        "answer": "Yes. You can cancel before check-in. After check-in the app blocks cancellation.",
        "followups": [
            {"type": "faq", "faq_id": "rsvp_checkin_rules"},
            {"type": "intent", "intent_id": "rsvp"},
            {"type": "intent", "intent_id": "events"},
        ],
    },
    {
        "id": "rsvp_checkin_rules",
        "label": "Can I cancel after check-in?",
        "answer": "No. Once your RSVP status is checked in cancellation is not allowed.",
        "followups": [
            {"type": "faq", "faq_id": "rsvp_change_cancel"},
            {"type": "intent", "intent_id": "rsvp"},
        ],
    },
    {
        "id": "rsvp_code",
        "label": "Where can I find my check-in code?",
        "answer": "Your check-in code is shown in RSVP confirmation notifications and organizer check-in uses that code.",
        "followups": [
            {"type": "intent", "intent_id": "notifications"},
            {"type": "intent", "intent_id": "rsvp"},
        ],
    },
    {
        "id": "engagement_credits",
        "label": "How do Engagement Credits work?",
        "answer": "After successful check-in students earn event Engagement Credits. Progress appears on dashboard student portal and My RSVPs.",
        "followups": [
            {"type": "intent", "intent_id": "student_portal"},
            {"type": "intent", "intent_id": "dashboard"},
            {"type": "intent", "intent_id": "rsvp"},
        ],
    },
    {
        "id": "profile_update_fields",
        "label": "What profile fields can I edit?",
        "answer": "You can edit username full name email and department from the profile page.",
        "followups": [
            {"type": "intent", "intent_id": "profile"},
            {"type": "intent", "intent_id": "settings"},
        ],
    },
    {
        "id": "theme_save",
        "label": "Will dark mode save automatically?",
        "answer": "Yes. Theme mode persists after refresh and restart using local storage plus cookie fallback.",
        "followups": [
            {"type": "intent", "intent_id": "settings"},
        ],
    },
    {
        "id": "chat_page_merged",
        "label": "Where is the Chat page?",
        "answer": "Chat is merged into the Friends page. Open Friends then use each user's Chat button.",
        "followups": [
            {"type": "intent", "intent_id": "friends_chat"},
            {"type": "navigate", "url_name": "friends", "label": "Open friends and chat", "description": "Open combined friends and chat page."},
        ],
    },
    {
        "id": "chat_unread",
        "label": "Why does chat notifier only appear sometimes?",
        "answer": "Notifier appears only when unread messages exist. If unread count is zero the notifier stays hidden.",
        "followups": [
            {"type": "intent", "intent_id": "friends_chat"},
            {"type": "navigate", "url_name": "friends", "label": "Open friends and chat", "description": "Open friend list and unread chats."},
        ],
    },
    {
        "id": "chat_multiple_windows",
        "label": "Can I open multiple chat windows?",
        "answer": "Yes for user chats. Each friend chat opens in the bottom strip. AI Helper stays as one single window.",
        "followups": [
            {"type": "intent", "intent_id": "friends_chat"},
        ],
    },
    {
        "id": "friend_request_flow",
        "label": "How do friend requests work?",
        "answer": "Send a request from Friends page with an optional message. Recipient can accept or decline from notifications or Friends page.",
        "followups": [
            {"type": "intent", "intent_id": "friends_chat"},
            {"type": "intent", "intent_id": "notifications"},
        ],
    },
    {
        "id": "chat_edit_delete",
        "label": "Can I edit or delete chat messages?",
        "answer": "Sender can edit within the edit window. Delete for everyone is sender only. Delete for me is available for each viewer.",
        "followups": [
            {"type": "intent", "intent_id": "friends_chat"},
        ],
    },
    {
        "id": "organizer_edit_mode",
        "label": "How does organizer Edit Mode work?",
        "answer": "Edit Mode enables inline changes. Save appears when there are changes. Unsaved changes are discarded when mode closes.",
        "followups": [
            {"type": "intent", "intent_id": "organizer_portal"},
        ],
    },
    {
        "id": "organizer_create_event",
        "label": "How do I create an event?",
        "answer": "Open Organizer Portal then use Create Event with title summary dates venue capacity tags and publish toggle.",
        "followups": [
            {"type": "intent", "intent_id": "organizer_portal"},
            {"type": "intent", "intent_id": "organizer_dashboard"},
        ],
    },
    {
        "id": "checkin_time_window",
        "label": "Why is check-in blocked before event starts?",
        "answer": "Check-in is only allowed during the event time window from start to end. Before start or after end the code is rejected.",
        "followups": [
            {"type": "intent", "intent_id": "checkin"},
            {"type": "intent", "intent_id": "event_checklist"},
        ],
    },
    {
        "id": "participants_remove_save",
        "label": "How do participant removals save?",
        "answer": "In Participants page use Edit Mode to select users then Save. Leaving edit mode without save discards pending removals.",
        "followups": [
            {"type": "intent", "intent_id": "participants"},
            {"type": "intent", "intent_id": "organizer_portal"},
        ],
    },
    {
        "id": "admin_add_user",
        "label": "How does admin add user work?",
        "answer": "Admin fills user details role and department then confirms with admin password to create account.",
        "followups": [
            {"type": "intent", "intent_id": "admin"},
        ],
    },
    {
        "id": "admin_edit_save",
        "label": "When does admin Save button appear?",
        "answer": "Save appears only in edit mode when data changes. Closing edit mode or leaving page without save discards unsaved edits.",
        "followups": [
            {"type": "intent", "intent_id": "admin"},
        ],
    },
    {
        "id": "admin_delete_user",
        "label": "Can admin delete users?",
        "answer": "Yes. Delete button appears in user edit mode. Admin cannot delete own account.",
        "followups": [
            {"type": "intent", "intent_id": "admin"},
        ],
    },
    {
        "id": "where_to_start",
        "label": "I am new where should I start?",
        "answer": "Start with Events then RSVP and Calendar. For setup details open Help Center.",
        "followups": [
            {"type": "intent", "intent_id": "events"},
            {"type": "intent", "intent_id": "help"},
        ],
    },
]

AI_INTENT_TO_SCENARIO = {
    "events": "events_rsvp",
    "rsvp": "events_rsvp",
    "calendar": "events_rsvp",
    "notifications": "events_rsvp",
    "dashboard": "account_profile",
    "profile": "account_profile",
    "settings": "account_profile",
    "student_portal": "account_profile",
    "friends_chat": "chat_social",
    "organizer_portal": "organizer_tools",
    "organizer_dashboard": "organizer_tools",
    "checkin": "organizer_tools",
    "participants": "organizer_tools",
    "event_checklist": "organizer_tools",
    "admin": "admin_tools",
    "help": "help_support",
}
AI_OPTIONS_MAX = 8
CHAT_MAX_BODY_LENGTH = 1200
CHAT_DELETED_PLACEHOLDER = "This message was deleted."


def _ai_back_to_menu_option():
    return {
        "type": "menu",
        "label": "Back to Situation Choices",
        "description": "Return to the first menu of situations.",
    }


def _read_json_dict_from_request(request):
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _ai_finalize_options(options, include_back=False):
    rows = []
    seen = set()
    for option in list(options or []):
        if not isinstance(option, dict):
            continue
        option_type = str(option.get("type", "")).strip()
        key_value = (
            option.get("scenario_id")
            or option.get("faq_id")
            or option.get("intent_id")
            or option.get("url")
            or option.get("label")
            or ""
        )
        dedupe_key = f"{option_type}:{key_value}"
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        rows.append(option)

    if include_back:
        back_option = _ai_back_to_menu_option()
        back_key = f"menu:{back_option['label']}"
        has_menu = any(str(item.get("type", "")).strip() == "menu" for item in rows)
        if not has_menu and back_key not in seen:
            rows.append(back_option)

    return rows[:AI_OPTIONS_MAX]


def _ai_build_scenario_option(scenario):
    return {
        "type": "scenario",
        "scenario_id": scenario["id"],
        "label": scenario["label"],
        "description": scenario["summary"],
    }


def _ai_find_scenario(scenario_id):
    for scenario in AI_HELPER_SCENARIOS:
        if scenario["id"] == scenario_id:
            return scenario
    return None


def _ai_find_faq(faq_id):
    for faq in AI_HELPER_FAQS:
        if faq["id"] == faq_id:
            return faq
    return None


def _ai_build_faq_option(faq):
    return {
        "type": "faq",
        "faq_id": faq["id"],
        "label": faq["label"],
        "description": "Common question",
    }


def _ai_normalize(value):
    cleaned = re.sub(r"[^a-z0-9\s]+", " ", (value or "").lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def _ai_user_role(user):
    if not user.is_authenticated:
        return None
    if user.is_superuser:
        return UserProfile.Role.TEST
    profile = getattr(user, "profile", None)
    return profile.role if profile else None


def _ai_intent_allowed(intent, user):
    if intent.get("auth_required") and not user.is_authenticated:
        return False
    allowed_roles = intent.get("roles")
    if not allowed_roles:
        return True
    role = _ai_user_role(user)
    return role in set(allowed_roles)


def _ai_build_intent_option(intent):
    return {
        "type": "intent",
        "intent_id": intent["id"],
        "label": intent["label"],
        "description": intent["summary"],
    }


def _ai_build_navigation_option(intent):
    return {
        "type": "navigate",
        "label": f"Open {intent['label']}",
        "description": intent["summary"],
        "url": reverse(intent["url_name"]),
    }


def _ai_build_option_from_descriptor(user, descriptor):
    if not isinstance(descriptor, dict):
        return None

    option_type = descriptor.get("type", "").strip().lower()
    if not option_type and descriptor.get("intent_id"):
        option_type = "intent"

    if option_type == "faq":
        faq = _ai_find_faq(descriptor.get("faq_id", ""))
        return _ai_build_faq_option(faq) if faq else None

    if option_type == "intent":
        intent = _ai_find_intent(descriptor.get("intent_id", ""))
        if not intent or not _ai_intent_allowed(intent, user):
            return None
        return _ai_build_intent_option(intent)

    if option_type == "intent_nav":
        intent = _ai_find_intent(descriptor.get("intent_id", ""))
        if not intent or not _ai_intent_allowed(intent, user):
            return None
        return _ai_build_navigation_option(intent)

    if option_type == "navigate":
        if descriptor.get("url_name"):
            return {
                "type": "navigate",
                "label": descriptor.get("label", "Open page"),
                "description": descriptor.get("description", ""),
                "url": reverse(descriptor["url_name"]),
            }
        if descriptor.get("url"):
            return {
                "type": "navigate",
                "label": descriptor.get("label", "Open page"),
                "description": descriptor.get("description", ""),
                "url": descriptor["url"],
            }
        return None

    if option_type == "menu":
        return {"type": "menu", "label": descriptor.get("label", "Show all situation options"), "description": "Show all situations."}

    return None


def _ai_score_intent(normalized_query, intent):
    if not normalized_query:
        return 0.0
    query_tokens = set(normalized_query.split())
    phrases = [intent["label"].lower(), *intent.get("keywords", [])]
    best = 0.0
    for phrase in phrases:
        normalized_phrase = _ai_normalize(phrase)
        if not normalized_phrase:
            continue
        phrase_tokens = set(normalized_phrase.split())
        token_overlap = 0.0
        if phrase_tokens:
            token_overlap = len(query_tokens & phrase_tokens) / len(phrase_tokens)
        sequence_score = SequenceMatcher(None, normalized_query, normalized_phrase).ratio()
        score = max(sequence_score, token_overlap)
        if normalized_query in normalized_phrase:
            score = max(score, 0.93)
        if normalized_phrase in normalized_query:
            score = max(score, 0.84)
        best = max(best, score)
    return best


def _ai_available_intents(user):
    return [intent for intent in AI_HELPER_INTENTS if _ai_intent_allowed(intent, user)]


def _ai_find_intent(intent_id):
    for intent in AI_HELPER_INTENTS:
        if intent["id"] == intent_id:
            return intent
    return None


def _ai_menu_payload(user):
    options = [_ai_build_scenario_option(scenario) for scenario in AI_HELPER_SCENARIOS]
    return {
        "reply": "Choose one situation below. I will show related guided options.",
        "options": _ai_finalize_options(options),
        "predictions": [],
        "confidence": 0.0,
    }


def _ai_scenario_payload(user, scenario):
    options = []
    for question in scenario.get("questions", []):
        built = _ai_build_option_from_descriptor(user, question)
        if built:
            options.append(built)

    if not options:
        options = _ai_menu_payload(user)["options"][:6]

    return {
        "reply": f"{scenario['label']} selected. Choose a related option below.",
        "options": _ai_finalize_options(options, include_back=True),
        "predictions": [],
        "confidence": 1.0,
    }


def _ai_faq_payload(user, faq):
    options = []
    for followup in faq.get("followups", []):
        built = _ai_build_option_from_descriptor(user, followup)
        if built:
            options.append(built)

    if not options:
        options = _ai_menu_payload(user)["options"][:6]

    return {
        "reply": faq["answer"],
        "options": _ai_finalize_options(options, include_back=True),
        "predictions": [],
        "confidence": 1.0,
    }


def _ai_access_denied_payload(user, intent):
    if intent.get("auth_required") and not user.is_authenticated:
        help_intent = _ai_find_intent("help")
        help_option = (
            _ai_build_intent_option(help_intent)
            if help_intent
            else {
                "type": "navigate",
                "label": "Open Help",
                "description": "Read help guides.",
                "url": reverse("help_page"),
            }
        )
        return {
            "reply": f"{intent['label']} needs sign in. You can login first or create a new account.",
            "options": _ai_finalize_options(
                [
                {
                    "type": "navigate",
                    "label": "Open Login",
                    "description": "Sign in to unlock private pages.",
                    "url": reverse("login"),
                },
                {
                    "type": "navigate",
                    "label": "Open Sign Up",
                    "description": "Create a new account.",
                    "url": reverse("register"),
                },
                help_option,
                ],
                include_back=True,
            ),
            "predictions": [],
            "confidence": 0.0,
        }

    fallback_options = []
    for fallback_id in ("events", "dashboard", "help"):
        fallback_intent = _ai_find_intent(fallback_id)
        if fallback_intent and _ai_intent_allowed(fallback_intent, user):
            fallback_options.append(_ai_build_intent_option(fallback_intent))
    return {
        "reply": f"You do not have access to {intent['label']}. Choose another task below.",
        "options": _ai_finalize_options(fallback_options, include_back=True),
        "predictions": [],
        "confidence": 0.0,
    }


def _ai_intent_payload(user, intent):
    if not _ai_intent_allowed(intent, user):
        return _ai_access_denied_payload(user, intent)

    options = [_ai_build_navigation_option(intent)]
    mapped_scenario_id = AI_INTENT_TO_SCENARIO.get(intent["id"])
    mapped_scenario = _ai_find_scenario(mapped_scenario_id) if mapped_scenario_id else None

    if mapped_scenario:
        for descriptor in mapped_scenario.get("questions", []):
            if descriptor.get("type") != "faq":
                continue
            built = _ai_build_option_from_descriptor(user, descriptor)
            if built:
                options.append(built)
            if len(options) >= 5:
                break
        options.append(_ai_build_scenario_option(mapped_scenario))
    else:
        for alternative in _ai_available_intents(user):
            if alternative["id"] == intent["id"]:
                continue
            options.append(_ai_build_intent_option(alternative))
            if len(options) >= 5:
                break
    return {
        "reply": f"Best match is {intent['label']}. Choose a common question below or open the page directly.",
        "options": _ai_finalize_options(options, include_back=True),
        "predictions": [{"intent_id": intent["id"], "label": intent["label"], "score": 1.0}],
        "confidence": 1.0,
    }


def _ai_predict_payload(user, raw_message):
    normalized_message = _ai_normalize(raw_message)
    if normalized_message in AI_MENU_TRIGGERS:
        return _ai_menu_payload(user)

    candidates = []
    for intent in AI_HELPER_INTENTS:
        score = _ai_score_intent(normalized_message, intent)
        candidates.append((score, intent))
    candidates.sort(key=lambda row: row[0], reverse=True)

    top_score, top_intent = candidates[0]
    top_predictions = [
        {"intent_id": intent["id"], "label": intent["label"], "score": round(score, 4)}
        for score, intent in candidates[:4]
        if score > 0
    ]

    if top_score >= 0.63:
        payload = _ai_intent_payload(user, top_intent)
        payload["confidence"] = round(top_score, 4)
        payload["predictions"] = top_predictions
        return payload

    options = []
    for score, intent in candidates[:6]:
        if score <= 0:
            continue
        if not _ai_intent_allowed(intent, user):
            continue
        options.append(_ai_build_intent_option(intent))

    if not options:
        options = _ai_menu_payload(user)["options"][:6]

    return {
        "reply": "I could not confirm one intent. Please choose one option below.",
        "options": _ai_finalize_options(options, include_back=True),
        "predictions": top_predictions,
        "confidence": round(top_score, 4),
    }


def organizer_required(view_func):
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect("login")
        profile = getattr(request.user, "profile", None)
        if request.user.is_superuser or (
            profile and profile.role in {UserProfile.Role.ORGANIZER, UserProfile.Role.TEST}
        ):
            return view_func(request, *args, **kwargs)
        raise Http404("Organizer access required")

    return _wrapped


def admin_required(view_func):
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect("login")
        profile = getattr(request.user, "profile", None)
        if request.user.is_superuser or (
            profile and profile.role in {UserProfile.Role.ADMIN, UserProfile.Role.TEST}
        ):
            return view_func(request, *args, **kwargs)
        raise Http404("Admin access required")

    return _wrapped


def organizer_or_admin_required(view_func):
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect("login")
        profile = getattr(request.user, "profile", None)
        allowed_roles = {UserProfile.Role.ORGANIZER, UserProfile.Role.ADMIN, UserProfile.Role.TEST}
        if request.user.is_superuser or (profile and profile.role in allowed_roles):
            return view_func(request, *args, **kwargs)
        raise Http404("Organizer/Admin access required")

    return _wrapped


def student_required(view_func):
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect("login")
        profile = getattr(request.user, "profile", None)
        if request.user.is_superuser:
            return view_func(request, *args, **kwargs)
        if profile and profile.role in {UserProfile.Role.STUDENT, UserProfile.Role.TEST}:
            return view_func(request, *args, **kwargs)
        raise Http404("Student access required")

    return _wrapped


def home(request):
    featured = (
        Event.objects.published()
        .upcoming()
        .with_metrics()
        .select_related("organizer")
        .prefetch_related("tags")
        .order_by("start_at")[:4]
    )
    context = {
        "featured_events": featured,
        "total_events": Event.objects.published().count(),
        "total_rsvps": RSVP.objects.filter(
            status__in=[RSVP.Status.REGISTERED, RSVP.Status.CHECKED_IN]
        ).count(),
        "tag_choices": Tag.objects.order_by("name"),
    }
    return render(request, "events/home.html", context)


def register_view(request):
    if request.user.is_authenticated:
        return redirect("home")

    if request.method == "POST":
        form = SignUpForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "Account created successfully.")
            return redirect("home")
    else:
        form = SignUpForm()
    return render(request, "events/register.html", {"form": form})


def event_list(request):
    q = request.GET.get("q", "").strip()
    tags = [slug.strip() for slug in request.GET.getlist("tag") if slug.strip()]
    organizer_query = request.GET.get("organizer", "").strip()
    start_date = request.GET.get("start_date", "").strip()
    end_date = request.GET.get("end_date", "").strip()
    sort = request.GET.get("sort", "newest").strip()

    events = Event.objects.published().with_metrics().select_related("organizer").prefetch_related("tags")
    if q:
        events = events.filter(Q(title__icontains=q) | Q(summary__icontains=q) | Q(venue__icontains=q))
    if organizer_query:
        events = events.filter(
            Q(organizer__username__icontains=organizer_query)
            | Q(organizer__first_name__icontains=organizer_query)
            | Q(organizer__last_name__icontains=organizer_query)
        )
    if tags:
        events = events.filter(tags__slug__in=tags).distinct()
    if start_date:
        try:
            start_date_obj = date.fromisoformat(start_date)
            events = events.filter(start_at__date__gte=start_date_obj)
        except ValueError:
            start_date = ""
    if end_date:
        try:
            end_date_obj = date.fromisoformat(end_date)
            events = events.filter(end_at__date__lte=end_date_obj)
        except ValueError:
            end_date = ""
    if sort == "oldest":
        events = events.order_by("start_at")
    else:
        sort = "newest"
        events = events.order_by("-start_at")
    has_active_filters = bool(tags or organizer_query or start_date or end_date or q or sort != "newest")

    context = {
        "events": events,
        "tag_choices": Tag.objects.order_by("name"),
        "selected_tags": tags,
        "selected_organizer": organizer_query,
        "search_query": q,
        "selected_start_date": start_date,
        "selected_end_date": end_date,
        "selected_sort": sort,
        "has_active_filters": has_active_filters,
    }
    return render(request, "events/event_list.html", context)


def event_detail(request, slug):
    event = get_object_or_404(Event.objects.prefetch_related("tags"), slug=slug)
    if not event.is_published and not event.can_manage(request.user):
        raise Http404("Event not found")

    user_rsvp = None
    if request.user.is_authenticated:
        user_rsvp = RSVP.objects.filter(event=event, user=request.user).first()
    context = {"event": event, "user_rsvp": user_rsvp}
    return render(request, "events/event_detail.html", context)


@login_required
def rsvp_action(request, slug):
    if request.method != "POST":
        return redirect("event_detail", slug=slug)

    event = get_object_or_404(Event, slug=slug, is_published=True)
    action = request.POST.get("action", "register")
    rsvp = RSVP.objects.filter(event=event, user=request.user).first()

    if action == "cancel":
        if not rsvp:
            messages.info(request, "You are not registered for this event.")
            return redirect("event_detail", slug=slug)
        if rsvp.status == RSVP.Status.CHECKED_IN:
            messages.error(request, "You cannot cancel after check-in.")
            return redirect("event_detail", slug=slug)
        rsvp.status = RSVP.Status.CANCELLED
        rsvp.save(update_fields=["status", "updated_at"])
        Notification.objects.create(
            user=request.user,
            event=event,
            message=f"You cancelled your RSVP for {event.title}.",
        )
        messages.success(request, "RSVP cancelled.")
        return redirect("event_detail", slug=slug)

    if not rsvp and event.is_full:
        messages.error(request, "This event is full.")
        return redirect("event_detail", slug=slug)

    if not rsvp:
        rsvp = RSVP.objects.create(event=event, user=request.user, status=RSVP.Status.REGISTERED)
        Notification.objects.create(
            user=request.user,
            event=event,
            message=f"RSVP confirmed for {event.title}. Your check-in code is {rsvp.checkin_code}.",
        )
        messages.success(request, "RSVP confirmed.")
        return redirect("event_detail", slug=slug)

    if rsvp.status == RSVP.Status.CANCELLED:
        if event.is_full:
            messages.error(request, "This event is full.")
            return redirect("event_detail", slug=slug)
        rsvp.status = RSVP.Status.REGISTERED
        rsvp.save(update_fields=["status", "updated_at"])
        Notification.objects.create(
            user=request.user,
            event=event,
            message=f"RSVP confirmed for {event.title}. Your check-in code is {rsvp.checkin_code}.",
        )
        messages.success(request, "RSVP confirmed.")
    else:
        messages.info(request, "You are already registered.")
    return redirect("event_detail", slug=slug)


@login_required
def my_rsvps(request):
    rsvps = (
        RSVP.objects.select_related("event")
        .filter(user=request.user)
        .order_by("-created_at")
    )
    credits_summary = get_engagement_credits_summary(request.user)
    return render(request, "events/my_rsvps.html", {"rsvps": rsvps, "credits_summary": credits_summary})


def get_engagement_credits_summary(user, year=None):
    local_year = year or timezone.localtime().year
    try:
        target = int(getattr(settings, "ENGAGEMENT_CREDITS_YEAR_TARGET", 100))
    except (TypeError, ValueError):
        target = 100
    target = max(1, target)

    earned = (
        RSVP.objects.filter(
            user=user,
            status=RSVP.Status.CHECKED_IN,
            event__start_at__year=local_year,
        ).aggregate(total=Sum("event__engagement_credits")).get("total")
        or 0
    )
    remaining = max(0, target - earned)
    progress_pct = min(100, int(round((earned / target) * 100)))
    return {
        "year": local_year,
        "target": target,
        "earned": earned,
        "remaining": remaining,
        "progress_pct": progress_pct,
    }


def get_timeline_state(event, now):
    if event.end_at < now:
        return "Ended", "ended"
    if event.start_at <= now <= event.end_at:
        return "Live", "live"
    return "Upcoming", "upcoming"


@login_required
def calendar_page(request):
    user = request.user
    profile = getattr(user, "profile", None)
    is_admin = user.is_superuser or bool(
        profile and profile.role in {UserProfile.Role.ADMIN, UserProfile.Role.TEST}
    )
    now = timezone.now()
    user_rsvp_event_ids = set(RSVP.objects.filter(user=user).values_list("event_id", flat=True))

    rows = []
    if is_admin:
        events = Event.objects.select_related("organizer").order_by("start_at")
        for event in events:
            is_involved = event.organizer_id == user.id or event.id in user_rsvp_event_ids
            timeline_label, timeline_key = get_timeline_state(event, now)
            rows.append(
                {
                    "event": event,
                    "relation": "Admin Access",
                    "rsvp_status": "-",
                    "involved_label": "Involved" if is_involved else "Not Involved",
                    "involved_key": "involved" if is_involved else "not-involved",
                    "timeline_label": timeline_label,
                    "timeline_key": timeline_key,
                }
            )
    else:
        user_rsvps = RSVP.objects.filter(user=user).select_related("event")
        rsvp_by_event_id = {rsvp.event_id: rsvp for rsvp in user_rsvps}
        events = (
            Event.objects.select_related("organizer")
            .filter(Q(organizer=user) | Q(rsvps__user=user))
            .distinct()
            .order_by("start_at")
        )
        for event in events:
            rsvp = rsvp_by_event_id.get(event.id)
            if event.organizer_id == user.id and rsvp:
                relation = "Organizer + Participant"
            elif event.organizer_id == user.id:
                relation = "Organizer"
            elif rsvp:
                relation = "Participant"
            else:
                relation = "Related"

            timeline_label, timeline_key = get_timeline_state(event, now)
            rows.append(
                {
                    "event": event,
                    "relation": relation,
                    "rsvp_status": rsvp.get_status_display() if rsvp else "-",
                    "involved_label": "Involved",
                    "involved_key": "involved",
                    "timeline_label": timeline_label,
                    "timeline_key": timeline_key,
                }
            )

    calendar_events = []
    for row in rows:
        event = row["event"]
        local_start = timezone.localtime(event.start_at)
        local_end = timezone.localtime(event.end_at)
        span_day = local_start.date()
        end_day = local_end.date()
        while span_day <= end_day:
            calendar_events.append(
                {
                    "date": span_day.isoformat(),
                    "event_id": event.id,
                    "title": event.title,
                    "venue": event.venue,
                    "organizer": event.organizer.username,
                    "start_at": local_start.strftime("%b %d, %Y %I:%M %p"),
                    "end_at": local_end.strftime("%b %d, %Y %I:%M %p"),
                    "relation": row["relation"],
                    "involved_label": row["involved_label"],
                    "involved_key": row["involved_key"],
                    "timeline_label": row["timeline_label"],
                }
            )
            span_day += timedelta(days=1)

    context = {
        "rows": rows,
        "calendar_events": calendar_events,
        "related_total": len(rows),
        "upcoming_total": sum(1 for row in rows if row["timeline_key"] == "upcoming"),
        "live_total": sum(1 for row in rows if row["timeline_key"] == "live"),
    }
    return render(request, "events/calendar.html", context)


@login_required
@require_GET
def mini_calendar_api(request):
    payload = get_mini_calendar_payload(
        request.user,
        year=request.GET.get("year"),
        month=request.GET.get("month"),
    )
    return JsonResponse(
        {
            "year": payload["mini_calendar_year"],
            "month": payload["mini_calendar_month"],
            "month_label": payload["mini_calendar_month_label"],
            "month_value": payload["mini_calendar_month_value"],
            "weeks": payload["mini_calendar_weeks"],
            "event_days": payload["mini_calendar_event_days"],
            "events_by_date": payload["mini_calendar_events_by_date"],
            "today_day": payload["mini_calendar_today_day"],
        }
    )


@login_required
def dashboard(request):
    now = timezone.now()
    upcoming_events = Event.objects.published().filter(end_at__gte=now).prefetch_related("tags")[:6]
    user_rsvps = RSVP.objects.filter(
        user=request.user,
        status__in=[RSVP.Status.REGISTERED, RSVP.Status.CHECKED_IN],
    ).count()
    upcoming_rsvps = RSVP.objects.filter(
        user=request.user,
        status__in=[RSVP.Status.REGISTERED, RSVP.Status.CHECKED_IN],
        event__start_at__gte=now,
    ).count()
    category_breakdown = (
        Event.objects.published()
        .values("category")
        .annotate(total=Count("id"))
        .order_by("-total")
    )
    recent_notifications = Notification.objects.filter(user=request.user).select_related("event")[:5]

    organizer_stats = None
    profile = getattr(request.user, "profile", None)
    if request.user.is_superuser or (profile and profile.is_organizer):
        organizer_stats = {
            "events_count": Event.objects.filter(organizer=request.user).count(),
            "registrations_count": RSVP.objects.filter(
                event__organizer=request.user,
                status__in=[RSVP.Status.REGISTERED, RSVP.Status.CHECKED_IN],
            ).count(),
            "checkins_count": RSVP.objects.filter(
                event__organizer=request.user,
                status=RSVP.Status.CHECKED_IN,
            ).count(),
        }

    credits_summary = get_engagement_credits_summary(request.user)

    context = {
        "upcoming_events": upcoming_events,
        "user_rsvps": user_rsvps,
        "upcoming_rsvps": upcoming_rsvps,
        "category_breakdown": category_breakdown,
        "recent_notifications": recent_notifications,
        "organizer_stats": organizer_stats,
        "credits_summary": credits_summary,
    }
    return render(request, "events/dashboard.html", context)


@login_required
def notifications(request):
    prune_read_notifications_for_user(request.user)

    if request.method == "POST":
        action = request.POST.get("action", "").strip()
        if action == "respond_friend_request":
            request_id = request.POST.get("friend_request_id", "").strip()
            decision = request.POST.get("decision", "").strip().lower()
            request_obj = FriendRequest.objects.filter(
                id=request_id,
                recipient=request.user,
                status=FriendRequest.Status.PENDING,
            ).select_related("sender", "recipient").first()
            if not request_obj:
                messages.error(request, "Friend request not found or already handled.")
                return redirect("notifications")
            if not respond_friend_request(request_obj, decision):
                messages.error(request, "Invalid friend request action.")
                return redirect("notifications")
            if decision == "accept":
                messages.success(request, f"You accepted {request_obj.sender.username}.")
            else:
                messages.info(request, f"You declined {request_obj.sender.username}.")
            return redirect("notifications")

    notifications_qs = Notification.objects.filter(user=request.user).select_related("event")[:30]
    incoming_requests = FriendRequest.objects.filter(
        recipient=request.user,
        status=FriendRequest.Status.PENDING,
    ).select_related("sender")
    Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
    return render(
        request,
        "events/notifications.html",
        {
            "notifications": notifications_qs,
            "incoming_requests": incoming_requests,
        },
    )


@login_required
def settings_page(request):
    return render(request, "events/settings.html")


def help_page(request):
    profile = getattr(request.user, "profile", None) if request.user.is_authenticated else None
    role_label = profile.get_role_display() if profile else "Guest"
    page_guides = []
    for guide in HELP_PAGE_GUIDES:
        page_guides.append(
            {
                **guide,
                "url": reverse(guide["url_name"]),
            }
        )
    context = {
        "role_label": role_label,
        "page_guides": page_guides,
        "function_guides": HELP_FUNCTION_GUIDES,
    }
    return render(request, "events/help.html", context)


def ai_helper_page(request):
    return render(request, "events/ai_helper.html")


@require_POST
def ai_helper_respond_api(request):
    message = ""
    selected_intent = ""
    selected_scenario = ""
    selected_faq = ""
    payload = _read_json_dict_from_request(request)

    message = str(payload.get("message", "")).strip()
    selected_intent = str(payload.get("intent_id", "")).strip()
    selected_scenario = str(payload.get("scenario_id", "")).strip()
    selected_faq = str(payload.get("faq_id", "")).strip()
    if not message:
        message = request.POST.get("message", "").strip()
    if not selected_intent:
        selected_intent = request.POST.get("intent_id", "").strip()
    if not selected_scenario:
        selected_scenario = request.POST.get("scenario_id", "").strip()
    if not selected_faq:
        selected_faq = request.POST.get("faq_id", "").strip()

    if selected_faq:
        faq = _ai_find_faq(selected_faq)
        if not faq:
            return JsonResponse({"error": "FAQ not found."}, status=404)
        response_payload = _ai_faq_payload(request.user, faq)
    elif selected_scenario:
        scenario = _ai_find_scenario(selected_scenario)
        if not scenario:
            return JsonResponse({"error": "Scenario not found."}, status=404)
        response_payload = _ai_scenario_payload(request.user, scenario)
    elif selected_intent == "__menu__":
        response_payload = _ai_menu_payload(request.user)
    elif selected_intent:
        intent = _ai_find_intent(selected_intent)
        if not intent:
            return JsonResponse({"error": "Intent not found."}, status=404)
        response_payload = _ai_intent_payload(request.user, intent)
    elif _ai_normalize(message) == "menu":
        response_payload = _ai_menu_payload(request.user)
    else:
        response_payload = _ai_predict_payload(request.user, message)

    response_payload["echo"] = message
    return JsonResponse(response_payload)


@login_required
def profile_page(request):
    if request.method == "POST":
        user_form = UserUpdateForm(request.POST, instance=request.user)
        profile_form = ProfileUpdateForm(request.POST, instance=request.user.profile)
        if user_form.is_valid() and profile_form.is_valid():
            user_form.save()
            profile_form.save()
            messages.success(request, "Profile updated successfully.")
            return redirect("profile")
    else:
        user_form = UserUpdateForm(instance=request.user)
        profile_form = ProfileUpdateForm(instance=request.user.profile)

    context = {
        "user_form": user_form,
        "profile_form": profile_form,
    }
    return render(request, "events/profile.html", context)


@login_required
@student_required
def student_portal(request):
    now = timezone.now()
    upcoming_events = Event.objects.published().filter(end_at__gte=now).prefetch_related("tags")[:8]
    my_active_rsvps = RSVP.objects.filter(
        user=request.user,
        status__in=[RSVP.Status.REGISTERED, RSVP.Status.CHECKED_IN],
    ).count()
    credits_summary = get_engagement_credits_summary(request.user)
    return render(
        request,
        "events/student_portal.html",
        {
            "upcoming_events": upcoming_events,
            "my_active_rsvps": my_active_rsvps,
            "credits_summary": credits_summary,
        },
    )


def get_friend_users(user):
    links = Friendship.objects.filter(Q(user1=user) | Q(user2=user)).select_related("user1", "user2")
    friends = []
    for link in links:
        friend = link.user2 if link.user1_id == user.id else link.user1
        friends.append(friend)
    return friends


def get_online_user_ids():
    online_user_ids = set()
    sessions = Session.objects.filter(expire_date__gte=timezone.now())
    for session in sessions:
        user_id = session.get_decoded().get("_auth_user_id")
        if user_id:
            try:
                online_user_ids.add(int(user_id))
            except (TypeError, ValueError):
                continue
    return online_user_ids


def _get_chat_retention_days():
    try:
        value = int(getattr(settings, "CHAT_MESSAGE_RETENTION_DAYS", 180))
    except (TypeError, ValueError):
        value = 180
    return max(1, value)


def _get_chat_pair_max_messages():
    try:
        value = int(getattr(settings, "CHAT_MESSAGE_MAX_PER_PAIR", 300))
    except (TypeError, ValueError):
        value = 300
    return max(1, value)


def _get_chat_edit_window_minutes():
    try:
        value = int(getattr(settings, "CHAT_EDIT_WINDOW_MINUTES", 10))
    except (TypeError, ValueError):
        value = 10
    return max(1, value)


def _get_read_notification_retention_days():
    try:
        value = int(getattr(settings, "READ_NOTIFICATION_RETENTION_DAYS", 60))
    except (TypeError, ValueError):
        value = 60
    return max(1, value)


def _chat_pair_queryset(user_a, user_b):
    return DirectMessage.objects.filter(
        Q(sender=user_a, recipient=user_b) | Q(sender=user_b, recipient=user_a)
    )


def _visible_chat_queryset(queryset, viewer):
    return queryset.exclude(
        Q(sender=viewer, hidden_by_sender=True) |
        Q(recipient=viewer, hidden_by_recipient=True)
    )


def _can_edit_message(msg, viewer):
    if msg.sender_id != viewer.id or msg.deleted_for_everyone:
        return False
    window_end = msg.created_at + timedelta(minutes=_get_chat_edit_window_minutes())
    return timezone.now() <= window_end


def _can_delete_for_everyone(msg, viewer):
    return msg.sender_id == viewer.id and not msg.deleted_for_everyone


def _mark_deleted_for_everyone(message_obj):
    message_obj.body = CHAT_DELETED_PLACEHOLDER
    message_obj.deleted_for_everyone = True
    message_obj.edited_at = None
    message_obj.is_read = True
    message_obj.save(update_fields=["body", "deleted_for_everyone", "edited_at", "is_read", "updated_at"])


def _delete_message_for_viewer(message_obj, viewer):
    if message_obj.sender_id == viewer.id:
        if message_obj.hidden_by_sender:
            return
        message_obj.hidden_by_sender = True
        message_obj.save(update_fields=["hidden_by_sender", "updated_at"])
        return
    if message_obj.recipient_id == viewer.id:
        if message_obj.hidden_by_recipient:
            return
        message_obj.hidden_by_recipient = True
        message_obj.save(update_fields=["hidden_by_recipient", "updated_at"])


def _extract_chat_body(request):
    body = request.POST.get("body", "")
    if body:
        return body.strip()
    payload = _read_json_dict_from_request(request)
    return str(payload.get("body", "")).strip()


def _extract_delete_mode(request):
    mode = request.POST.get("mode", "")
    if mode:
        return mode.strip().lower()
    payload = _read_json_dict_from_request(request)
    return str(payload.get("mode", "")).strip().lower()


def _serialize_direct_message(msg, viewer):
    return {
        "id": msg.id,
        "mine": msg.sender_id == viewer.id,
        "body": msg.body,
        "created_at": timezone.localtime(msg.created_at).strftime("%b %d, %I:%M %p"),
        "edited_at": timezone.localtime(msg.edited_at).strftime("%b %d, %I:%M %p") if msg.edited_at else "",
        "is_deleted_for_everyone": msg.deleted_for_everyone,
        "can_edit": _can_edit_message(msg, viewer),
        "can_delete_me": True,
        "can_delete_everyone": _can_delete_for_everyone(msg, viewer),
    }


def prune_direct_messages_for_pair(user_a, user_b):
    if not user_a or not user_b:
        return 0

    pair_qs = _chat_pair_queryset(user_a, user_b)

    deleted_total = 0
    cutoff = timezone.now() - timedelta(days=_get_chat_retention_days())
    deleted_old, _ = pair_qs.filter(created_at__lt=cutoff).delete()
    deleted_total += deleted_old

    max_messages = _get_chat_pair_max_messages()
    keep_ids = list(
        pair_qs.order_by("-created_at", "-id").values_list("id", flat=True)[:max_messages]
    )
    if keep_ids:
        deleted_overflow, _ = pair_qs.exclude(id__in=keep_ids).delete()
    else:
        deleted_overflow, _ = pair_qs.delete()
    deleted_total += deleted_overflow
    return deleted_total


def prune_read_notifications_for_user(user):
    cutoff = timezone.now() - timedelta(days=_get_read_notification_retention_days())
    deleted_count, _ = Notification.objects.filter(
        user=user,
        is_read=True,
        created_at__lt=cutoff,
    ).delete()
    return deleted_count


def get_chat_friend_or_404(user, username):
    friend = get_object_or_404(User, username=username)
    if friend.id == user.id:
        raise Http404("Chat target not allowed")
    if not Friendship.are_friends(user, friend):
        raise Http404("Friendship required")
    return friend


@login_required
def friend_detail(request, username):
    friend = get_object_or_404(User, username=username)
    if friend.id == request.user.id:
        return redirect("profile")
    if not Friendship.are_friends(request.user, friend):
        raise Http404("Friendship required")

    profile = getattr(friend, "profile", None)
    is_online = friend.id in get_online_user_ids()
    return render(
        request,
        "events/friend_detail.html",
        {
            "friend_user": friend,
            "friend_profile": profile,
            "is_online": is_online,
        },
    )


def send_friend_request(sender, recipient, raw_message):
    message_text = raw_message.strip() if raw_message else ""
    if not message_text:
        message_text = FriendRequest.build_default_message(sender)

    existing_outgoing = FriendRequest.objects.filter(
        sender=sender,
        recipient=recipient,
        status=FriendRequest.Status.PENDING,
    ).first()
    if existing_outgoing:
        existing_outgoing.message = message_text
        existing_outgoing.save(update_fields=["message", "updated_at"])
        return existing_outgoing, False, "already_pending_outgoing"

    existing_incoming = FriendRequest.objects.filter(
        sender=recipient,
        recipient=sender,
        status=FriendRequest.Status.PENDING,
    ).first()
    if existing_incoming:
        return existing_incoming, False, "pending_incoming_exists"

    request_obj = FriendRequest.objects.create(
        sender=sender,
        recipient=recipient,
        message=message_text,
    )
    Notification.objects.create(
        user=recipient,
        message=f"Friend request from {sender.username}: \"{message_text}\"",
    )
    return request_obj, True, "created"


def respond_friend_request(request_obj, decision):
    if request_obj.status != FriendRequest.Status.PENDING:
        return False

    if decision == "accept":
        Friendship.add_friendship(request_obj.sender, request_obj.recipient)
        request_obj.status = FriendRequest.Status.ACCEPTED
        request_obj.responded_at = timezone.now()
        request_obj.save(update_fields=["status", "responded_at", "updated_at"])
        Notification.objects.create(
            user=request_obj.sender,
            message=f"{request_obj.recipient.username} accepted your friend request.",
        )
        FriendRequest.objects.filter(
            sender=request_obj.recipient,
            recipient=request_obj.sender,
            status=FriendRequest.Status.PENDING,
        ).update(status=FriendRequest.Status.CANCELLED, responded_at=timezone.now(), updated_at=timezone.now())
        return True

    if decision == "decline":
        request_obj.status = FriendRequest.Status.DECLINED
        request_obj.responded_at = timezone.now()
        request_obj.save(update_fields=["status", "responded_at", "updated_at"])
        Notification.objects.create(
            user=request_obj.sender,
            message=f"{request_obj.recipient.username} declined your friend request.",
        )
        return True

    return False


@login_required
def friends_page(request):
    form = AddFriendForm()
    if request.method == "POST":
        action = request.POST.get("action", "send_request").strip()

        if action == "respond_request":
            request_id = request.POST.get("friend_request_id", "").strip()
            decision = request.POST.get("decision", "").strip().lower()
            request_obj = FriendRequest.objects.filter(
                id=request_id,
                recipient=request.user,
                status=FriendRequest.Status.PENDING,
            ).select_related("sender", "recipient").first()
            if not request_obj:
                messages.error(request, "Friend request not found or already handled.")
                return redirect("friends")
            if not respond_friend_request(request_obj, decision):
                messages.error(request, "Invalid friend request action.")
                return redirect("friends")

            if decision == "accept":
                messages.success(request, f"You are now friends with {request_obj.sender.username}.")
            else:
                messages.info(request, f"Friend request from {request_obj.sender.username} declined.")
            return redirect("friends")

        form = AddFriendForm(request.POST)
        if form.is_valid():
            username = form.cleaned_data["username"].strip()
            request_message = form.cleaned_data.get("request_message", "").strip()
            target = User.objects.filter(username__iexact=username).first()
            if not target:
                messages.error(request, "User not found.")
                return redirect("friends")
            if target.id == request.user.id:
                messages.error(request, "You cannot add yourself.")
                return redirect("friends")
            if Friendship.are_friends(request.user, target):
                messages.info(request, f"{target.username} is already your friend.")
                return redirect("friends")

            _, created, reason = send_friend_request(request.user, target, request_message)
            if created:
                messages.success(request, f"Friend request sent to {target.username}.")
            elif reason == "already_pending_outgoing":
                messages.info(request, f"You already sent a request to {target.username}. Message updated.")
            elif reason == "pending_incoming_exists":
                messages.info(
                    request,
                    f"{target.username} already sent you a request. Check incoming requests to accept or decline.",
                )
            return redirect("friends")
        messages.error(request, "Please fill a valid username and message.")

    online_user_ids = get_online_user_ids()
    friends = []
    for friend in get_friend_users(request.user):
        is_online = friend.id in online_user_ids
        unread_count = DirectMessage.objects.filter(
            sender=friend,
            recipient=request.user,
            is_read=False,
            hidden_by_recipient=False,
            deleted_for_everyone=False,
        ).count()
        friends.append(
            {
                "user": friend,
                "is_online": is_online,
                "unread_count": unread_count,
                "has_unread": unread_count > 0,
            }
        )
    friends.sort(key=lambda row: row["user"].username.lower())

    incoming_requests = FriendRequest.objects.filter(
        recipient=request.user,
        status=FriendRequest.Status.PENDING,
    ).select_related("sender")
    outgoing_requests = FriendRequest.objects.filter(
        sender=request.user,
        status=FriendRequest.Status.PENDING,
    ).select_related("recipient")

    return render(
        request,
        "events/friends.html",
        {
            "form": form,
            "friends": friends,
            "incoming_requests": incoming_requests,
            "outgoing_requests": outgoing_requests,
        },
    )


@login_required
def chats_page(request):
    return redirect("friends")


@login_required
def chat_room(request, username):
    try:
        friend = get_chat_friend_or_404(request.user, username)
    except Http404:
        messages.error(request, "You can only chat with friends.")
        return redirect("friends")

    pair_qs = _chat_pair_queryset(request.user, friend)
    form = DirectMessageForm()
    if request.method == "POST":
        action = request.POST.get("action", "send").strip()
        if action == "send":
            form = DirectMessageForm(request.POST)
            if form.is_valid():
                DirectMessage.objects.create(
                    sender=request.user,
                    recipient=friend,
                    body=form.cleaned_data["body"].strip(),
                )
                return redirect("chat_room", username=friend.username)
        else:
            message_id = request.POST.get("message_id", "").strip()
            message_obj = pair_qs.filter(id=message_id).first()
            if not message_obj:
                messages.error(request, "Message not found.")
                return redirect("chat_room", username=friend.username)

            if action == "edit":
                if not _can_edit_message(message_obj, request.user):
                    messages.error(request, "This message can no longer be edited.")
                    return redirect("chat_room", username=friend.username)
                new_body = request.POST.get("edit_body", "").strip()
                if not new_body:
                    messages.error(request, "Edited message cannot be empty.")
                    return redirect("chat_room", username=friend.username)
                if len(new_body) > CHAT_MAX_BODY_LENGTH:
                    messages.error(request, "Edited message is too long.")
                    return redirect("chat_room", username=friend.username)
                message_obj.body = new_body
                message_obj.edited_at = timezone.now()
                message_obj.save(update_fields=["body", "edited_at", "updated_at"])
                return redirect("chat_room", username=friend.username)

            if action == "delete_me":
                _delete_message_for_viewer(message_obj, request.user)
                return redirect("chat_room", username=friend.username)

            if action == "delete_everyone":
                if not _can_delete_for_everyone(message_obj, request.user):
                    messages.error(request, "You can only delete your own message for everyone.")
                    return redirect("chat_room", username=friend.username)
                _mark_deleted_for_everyone(message_obj)
                return redirect("chat_room", username=friend.username)

            messages.error(request, "Invalid chat action.")
            return redirect("chat_room", username=friend.username)

    visible_messages = _visible_chat_queryset(pair_qs.order_by("created_at"), request.user)
    DirectMessage.objects.filter(
        sender=friend,
        recipient=request.user,
        is_read=False,
        hidden_by_recipient=False,
        deleted_for_everyone=False,
    ).update(is_read=True)

    message_rows = []
    for msg in visible_messages:
        message_rows.append(
            {
                "obj": msg,
                "mine": msg.sender_id == request.user.id,
                "can_edit": _can_edit_message(msg, request.user),
                "can_delete_everyone": _can_delete_for_everyone(msg, request.user),
                "edited_at_label": (
                    timezone.localtime(msg.edited_at).strftime("%b %d, %I:%M %p") if msg.edited_at else ""
                ),
            }
        )

    return render(
        request,
        "events/chat_room.html",
        {
            "friend": friend,
            "message_rows": message_rows,
            "form": form,
        },
    )


@login_required
@require_GET
def chat_friends_api(request):
    friends = get_friend_users(request.user)
    online_user_ids = get_online_user_ids()
    rows = []
    for friend in friends:
        last_message = _visible_chat_queryset(
            _chat_pair_queryset(request.user, friend),
            request.user,
        ).order_by("-created_at").first()
        unread_count = DirectMessage.objects.filter(
            sender=friend,
            recipient=request.user,
            is_read=False,
            hidden_by_recipient=False,
            deleted_for_everyone=False,
        ).count()
        rows.append(
            {
                "username": friend.username,
                "name": friend.get_full_name() or friend.username,
                "is_online": friend.id in online_user_ids,
                "unread_count": unread_count,
                "last_message": (
                    (CHAT_DELETED_PLACEHOLDER if last_message.deleted_for_everyone else last_message.body[:120])
                    if last_message else ""
                ),
                "last_message_at": (
                    timezone.localtime(last_message.created_at).strftime("%Y-%m-%d %H:%M")
                    if last_message
                    else ""
                ),
            }
        )

    rows.sort(
        key=lambda row: row["last_message_at"] or "",
        reverse=True,
    )
    return JsonResponse({"friends": rows})


@login_required
@require_GET
def chat_messages_api(request, username):
    friend = get_chat_friend_or_404(request.user, username)
    prune_direct_messages_for_pair(request.user, friend)
    messages_qs = _visible_chat_queryset(
        _chat_pair_queryset(request.user, friend),
        request.user,
    ).order_by("-created_at")[:80]
    messages_list = list(messages_qs)[::-1]
    DirectMessage.objects.filter(
        sender=friend,
        recipient=request.user,
        is_read=False,
        hidden_by_recipient=False,
        deleted_for_everyone=False,
    ).update(is_read=True)

    payload = []
    for msg in messages_list:
        payload.append(_serialize_direct_message(msg, request.user))

    return JsonResponse(
        {
            "friend": {
                "username": friend.username,
                "name": friend.get_full_name() or friend.username,
                "is_online": friend.id in get_online_user_ids(),
            },
            "messages": payload,
        }
    )


@login_required
@require_POST
def chat_send_api(request, username):
    friend = get_chat_friend_or_404(request.user, username)
    body = _extract_chat_body(request)

    if not body:
        return JsonResponse({"error": "Message cannot be empty."}, status=400)
    if len(body) > CHAT_MAX_BODY_LENGTH:
        return JsonResponse({"error": "Message is too long."}, status=400)

    message = DirectMessage.objects.create(
        sender=request.user,
        recipient=friend,
        body=body,
    )
    prune_direct_messages_for_pair(request.user, friend)
    return JsonResponse(
        {
            "ok": True,
            "message": _serialize_direct_message(message, request.user),
        }
    )


@login_required
@require_POST
def chat_edit_api(request, username, message_id):
    friend = get_chat_friend_or_404(request.user, username)
    message_obj = _chat_pair_queryset(request.user, friend).filter(id=message_id).first()
    if not message_obj:
        return JsonResponse({"error": "Message not found."}, status=404)
    if not _can_edit_message(message_obj, request.user):
        return JsonResponse({"error": "This message can no longer be edited."}, status=403)

    body = _extract_chat_body(request)

    if not body:
        return JsonResponse({"error": "Edited message cannot be empty."}, status=400)
    if len(body) > CHAT_MAX_BODY_LENGTH:
        return JsonResponse({"error": "Edited message is too long."}, status=400)

    message_obj.body = body
    message_obj.edited_at = timezone.now()
    message_obj.save(update_fields=["body", "edited_at", "updated_at"])
    return JsonResponse({"ok": True, "message": _serialize_direct_message(message_obj, request.user)})


@login_required
@require_POST
def chat_delete_api(request, username, message_id):
    friend = get_chat_friend_or_404(request.user, username)
    message_obj = _chat_pair_queryset(request.user, friend).filter(id=message_id).first()
    if not message_obj:
        return JsonResponse({"error": "Message not found."}, status=404)

    mode = _extract_delete_mode(request)

    if mode == "everyone":
        if not _can_delete_for_everyone(message_obj, request.user):
            return JsonResponse({"error": "You can only delete your own message for everyone."}, status=403)
        _mark_deleted_for_everyone(message_obj)
        return JsonResponse({"ok": True, "scope": "everyone", "message": _serialize_direct_message(message_obj, request.user)})

    if mode == "me":
        if message_obj.sender_id != request.user.id and message_obj.recipient_id != request.user.id:
            return JsonResponse({"error": "Message not found."}, status=404)
        _delete_message_for_viewer(message_obj, request.user)
        return JsonResponse({"ok": True, "scope": "me"})

    return JsonResponse({"error": "Invalid delete mode."}, status=400)


@login_required
def sidebar_preferences(request):
    if request.method == "POST":
        form = SidebarPreferencesForm(request.POST, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Sidebar preferences updated.")
            return redirect("sidebar_preferences")
    else:
        form = SidebarPreferencesForm(user=request.user)
    return render(request, "events/sidebar_preferences.html", {"form": form})


@login_required
@admin_required
def admin_panel(request):
    users = User.objects.select_related("profile").order_by("username")
    event_rows = Event.objects.select_related("organizer").order_by("-created_at")
    role_choices = set(UserProfile.Role.values)
    category_choices = set(Event.Category.values)

    if request.method == "POST":
        action = request.POST.get("action", "")
        if action == "create_user":
            username = request.POST.get("new_username", "").strip()
            email = request.POST.get("new_email", "").strip()
            password = request.POST.get("new_password", "").strip()
            role = request.POST.get("new_role", "").strip()
            department = request.POST.get("new_department", "").strip()
            first_name = request.POST.get("new_first_name", "").strip()
            last_name = request.POST.get("new_last_name", "").strip()
            admin_password = request.POST.get("admin_password", "").strip()

            if not request.user.check_password(admin_password):
                messages.error(request, "Admin password is incorrect.")
                return redirect("admin_panel")
            if not username or not email or not password:
                messages.error(request, "Username, email and password are required.")
                return redirect("admin_panel")
            if role not in role_choices:
                messages.error(request, "Invalid role for new user.")
                return redirect("admin_panel")
            if User.objects.filter(username__iexact=username).exists():
                messages.error(request, f"Username '{username}' already exists.")
                return redirect("admin_panel")
            try:
                validate_email(email)
            except ValidationError:
                messages.error(request, "Invalid email format.")
                return redirect("admin_panel")
            if User.objects.filter(email__iexact=email).exists():
                messages.error(request, f"Email '{email}' is already used.")
                return redirect("admin_panel")
            if len(password) < 4:
                messages.error(request, "Password must be at least 4 characters.")
                return redirect("admin_panel")

            new_user = User.objects.create_user(
                username=username,
                email=email,
                password=password,
                first_name=first_name,
                last_name=last_name,
            )
            profile = new_user.profile
            profile.role = role
            profile.department = department
            profile.save(update_fields=["role", "department"])
            messages.success(request, f"User '{username}' created successfully.")
            return redirect("admin_panel")

        if action == "update_users":
            updated = 0
            deleted = 0
            for user_obj in list(users):
                if f"user_{user_obj.id}_delete" in request.POST:
                    if user_obj.id == request.user.id:
                        messages.error(request, "You cannot delete your own account.")
                        return redirect("admin_panel")
                    username = user_obj.username
                    user_obj.delete()
                    deleted += 1
                    messages.info(request, f"Deleted user '{username}'.")
                    continue

                new_email = request.POST.get(f"user_{user_obj.id}_email", "").strip()
                new_role = request.POST.get(f"user_{user_obj.id}_role", "").strip()

                if not new_email:
                    messages.error(request, f"Email cannot be empty for {user_obj.username}.")
                    return redirect("admin_panel")
                try:
                    validate_email(new_email)
                except ValidationError:
                    messages.error(request, f"Invalid email for {user_obj.username}.")
                    return redirect("admin_panel")

                if new_role not in role_choices:
                    messages.error(request, f"Invalid role for {user_obj.username}.")
                    return redirect("admin_panel")

                changed = False
                if user_obj.email != new_email:
                    user_obj.email = new_email
                    user_obj.save(update_fields=["email"])
                    changed = True
                if user_obj.profile.role != new_role:
                    user_obj.profile.role = new_role
                    user_obj.profile.save(update_fields=["role"])
                    changed = True
                if changed:
                    updated += 1

            messages.success(
                request,
                f"Admin changes saved ({updated} users updated, {deleted} users deleted).",
            )
            return redirect("admin_panel")

        if action == "update_events":
            updated = 0
            current_tz = timezone.get_current_timezone()
            for event in event_rows:
                title = request.POST.get(f"event_{event.id}_title", "").strip()
                venue = request.POST.get(f"event_{event.id}_venue", "").strip()
                category = request.POST.get(f"event_{event.id}_category", "").strip()
                start_raw = request.POST.get(f"event_{event.id}_start_at", "").strip()
                end_raw = request.POST.get(f"event_{event.id}_end_at", "").strip()
                capacity_raw = request.POST.get(f"event_{event.id}_capacity", "").strip()
                credits_raw = request.POST.get(f"event_{event.id}_engagement_credits", "").strip()
                is_published = f"event_{event.id}_is_published" in request.POST

                if not title or not venue:
                    messages.error(request, f"Title and venue are required for event #{event.id}.")
                    return redirect("admin_panel")
                if category not in category_choices:
                    messages.error(request, f"Invalid category for event {event.title}.")
                    return redirect("admin_panel")
                try:
                    capacity = int(capacity_raw)
                    if capacity < 1:
                        raise ValueError
                except ValueError:
                    messages.error(request, f"Invalid capacity for event {event.title}.")
                    return redirect("admin_panel")
                if credits_raw:
                    try:
                        engagement_credits = int(credits_raw)
                        if engagement_credits < 1:
                            raise ValueError
                    except ValueError:
                        messages.error(request, f"Invalid Engagement Credits for event {event.title}.")
                        return redirect("admin_panel")
                else:
                    engagement_credits = event.engagement_credits
                try:
                    start_dt = datetime.strptime(start_raw, "%Y-%m-%dT%H:%M")
                    end_dt = datetime.strptime(end_raw, "%Y-%m-%dT%H:%M")
                except ValueError:
                    messages.error(request, f"Invalid date format for event {event.title}.")
                    return redirect("admin_panel")

                start_at = timezone.make_aware(start_dt, current_tz) if timezone.is_naive(start_dt) else start_dt
                end_at = timezone.make_aware(end_dt, current_tz) if timezone.is_naive(end_dt) else end_dt
                if end_at <= start_at:
                    messages.error(request, f"End date must be later than start date for {event.title}.")
                    return redirect("admin_panel")

                changed = False
                if event.title != title:
                    event.title = title
                    changed = True
                if event.venue != venue:
                    event.venue = venue
                    changed = True
                if event.category != category:
                    event.category = category
                    changed = True
                if event.start_at != start_at:
                    event.start_at = start_at
                    changed = True
                if event.end_at != end_at:
                    event.end_at = end_at
                    changed = True
                if event.capacity != capacity:
                    event.capacity = capacity
                    changed = True
                if event.engagement_credits != engagement_credits:
                    event.engagement_credits = engagement_credits
                    changed = True
                if event.is_published != is_published:
                    event.is_published = is_published
                    changed = True

                if changed:
                    event.full_clean()
                    event.save()
                    updated += 1

            messages.success(request, f"Event changes saved ({updated} records updated).")
            return redirect("admin_panel")

    users = users.annotate(
        rsvp_total=Count(
            "rsvps",
            filter=Q(rsvps__status__in=[RSVP.Status.REGISTERED, RSVP.Status.CHECKED_IN]),
            distinct=True,
        ),
        organized_total=Count("organized_events", distinct=True),
    )
    events = (
        Event.objects.select_related("organizer")
        .annotate(
            registered_count=Count("rsvps", filter=Q(rsvps__status=RSVP.Status.REGISTERED), distinct=True),
            checked_in_count=Count("rsvps", filter=Q(rsvps__status=RSVP.Status.CHECKED_IN), distinct=True),
        )
        .prefetch_related("tags")
        .order_by("-created_at")
    )
    context = {
        "users": users,
        "role_options": UserProfile.Role.choices,
        "events": events,
        "event_category_options": Event.Category.choices,
        "total_users": users.count(),
        "total_events": events.count(),
    }
    return render(request, "events/admin_panel.html", context)


@login_required
@organizer_required
def organizer_portal(request):
    profile = getattr(request.user, "profile", None)
    if request.user.is_superuser or (
        profile and profile.role in {UserProfile.Role.ADMIN, UserProfile.Role.TEST}
    ):
        events_qs = Event.objects.with_metrics().prefetch_related("tags").order_by("-created_at")
    else:
        events_qs = (
            Event.objects.filter(organizer=request.user)
            .with_metrics()
            .prefetch_related("tags")
            .order_by("-created_at")
        )
    visible_events = list(events_qs[:10])
    manageable_events = [event for event in visible_events if event.can_manage(request.user)]
    category_choices = set(Event.Category.values)

    if request.method == "POST":
        action = request.POST.get("action", "")
        if action == "update_events":
            updated = 0
            deleted = 0
            current_tz = timezone.get_current_timezone()

            for event in manageable_events:
                if f"event_{event.id}_delete" in request.POST:
                    event.delete()
                    deleted += 1
                    continue

                title = request.POST.get(f"event_{event.id}_title", "").strip()
                venue = request.POST.get(f"event_{event.id}_venue", "").strip()
                category = request.POST.get(f"event_{event.id}_category", "").strip()
                start_raw = request.POST.get(f"event_{event.id}_start_at", "").strip()
                end_raw = request.POST.get(f"event_{event.id}_end_at", "").strip()
                capacity_raw = request.POST.get(f"event_{event.id}_capacity", "").strip()
                credits_raw = request.POST.get(f"event_{event.id}_engagement_credits", "").strip()
                is_published = f"event_{event.id}_is_published" in request.POST

                if not title or not venue:
                    messages.error(request, f"Title and venue are required for event #{event.id}.")
                    return redirect("organizer_portal")
                if category not in category_choices:
                    messages.error(request, f"Invalid category for event #{event.id}.")
                    return redirect("organizer_portal")
                try:
                    capacity = int(capacity_raw)
                    if capacity < 1:
                        raise ValueError
                except ValueError:
                    messages.error(request, f"Invalid capacity for event #{event.id}.")
                    return redirect("organizer_portal")
                if credits_raw:
                    try:
                        engagement_credits = int(credits_raw)
                        if engagement_credits < 1:
                            raise ValueError
                    except ValueError:
                        messages.error(request, f"Invalid Engagement Credits for event #{event.id}.")
                        return redirect("organizer_portal")
                else:
                    engagement_credits = event.engagement_credits
                try:
                    start_dt = datetime.strptime(start_raw, "%Y-%m-%dT%H:%M")
                    end_dt = datetime.strptime(end_raw, "%Y-%m-%dT%H:%M")
                except ValueError:
                    messages.error(request, f"Invalid date format for event #{event.id}.")
                    return redirect("organizer_portal")

                start_at = timezone.make_aware(start_dt, current_tz) if timezone.is_naive(start_dt) else start_dt
                end_at = timezone.make_aware(end_dt, current_tz) if timezone.is_naive(end_dt) else end_dt
                if end_at <= start_at:
                    messages.error(request, f"End date must be later than start date for event #{event.id}.")
                    return redirect("organizer_portal")

                changed = False
                if event.title != title:
                    event.title = title
                    changed = True
                if event.venue != venue:
                    event.venue = venue
                    changed = True
                if event.category != category:
                    event.category = category
                    changed = True
                if event.start_at != start_at:
                    event.start_at = start_at
                    changed = True
                if event.end_at != end_at:
                    event.end_at = end_at
                    changed = True
                if event.capacity != capacity:
                    event.capacity = capacity
                    changed = True
                if event.engagement_credits != engagement_credits:
                    event.engagement_credits = engagement_credits
                    changed = True
                if event.is_published != is_published:
                    event.is_published = is_published
                    changed = True

                if changed:
                    event.full_clean()
                    event.save()
                    updated += 1

            if updated or deleted:
                messages.success(request, f"Organizer changes saved ({updated} updated, {deleted} deleted).")
            else:
                messages.info(request, "No changes to save.")
            return redirect("organizer_portal")

    event_rows = [
        {
            "event": event,
            "can_manage": event.can_manage(request.user),
        }
        for event in visible_events
    ]
    return render(
        request,
        "events/organizer_portal.html",
        {
            "event_rows": event_rows,
            "event_category_options": Event.Category.choices,
            "has_manageable_events": bool(manageable_events),
        },
    )


@login_required
@organizer_required
def organizer_dashboard(request):
    events = (
        Event.objects.filter(organizer=request.user)
        .annotate(
            registered_count=Count("rsvps", filter=Q(rsvps__status=RSVP.Status.REGISTERED)),
            checked_in_count=Count("rsvps", filter=Q(rsvps__status=RSVP.Status.CHECKED_IN)),
        )
        .prefetch_related("tags")
        .order_by("start_at")
    )
    total_events = events.count()
    total_registrations = RSVP.objects.filter(
        event__organizer=request.user, status__in=[RSVP.Status.REGISTERED, RSVP.Status.CHECKED_IN]
    ).count()
    event_rows = [
        {
            "event": event,
            "can_manage": event.can_manage(request.user),
        }
        for event in events
    ]
    context = {
        "event_rows": event_rows,
        "total_events": total_events,
        "total_registrations": total_registrations,
    }
    return render(request, "events/organizer_dashboard.html", context)


@login_required
@organizer_required
def event_create(request):
    if request.method == "POST":
        form = EventForm(request.POST)
        if form.is_valid():
            event = form.save(commit=False)
            event.organizer = request.user
            event.save()
            messages.success(request, "Event created.")
            return redirect("organizer_dashboard")
    else:
        form = EventForm()
    return render(request, "events/event_form.html", {"form": form, "mode": "create"})


@login_required
@organizer_required
def event_update(request, slug):
    event = get_object_or_404(Event, slug=slug)
    if not event.can_manage(request.user):
        raise Http404("Event not found")

    if request.method == "POST":
        form = EventForm(request.POST, instance=event)
        if form.is_valid():
            form.save()
            messages.success(request, "Event updated.")
            return redirect("organizer_dashboard")
    else:
        form = EventForm(instance=event)
    return render(request, "events/event_form.html", {"form": form, "mode": "edit", "event": event})


@login_required
@organizer_required
def event_delete(request, slug):
    event = get_object_or_404(Event, slug=slug)
    if not event.can_manage(request.user):
        raise Http404("Event not found")

    if request.method == "POST":
        event.delete()
        messages.success(request, "Event deleted.")
        return redirect("organizer_dashboard")
    return render(request, "events/event_confirm_delete.html", {"event": event})


def get_checkin_events_for_user(user):
    profile = getattr(user, "profile", None)
    events = Event.objects.select_related("organizer")
    if user.is_superuser or (profile and profile.role in {UserProfile.Role.ADMIN, UserProfile.Role.TEST}):
        return events.order_by("start_at")
    return events.filter(organizer=user).order_by("start_at")


@login_required
@organizer_required
def checkin_center(request):
    events_qs = get_checkin_events_for_user(request.user)
    selected_event_id = (request.GET.get("event") or "").strip()
    selected_event = events_qs.filter(id=selected_event_id).first() if selected_event_id else None

    form = CheckInForm(request.POST or None, organizer=request.user)
    if request.method == "GET" and selected_event:
        form.fields["event"].initial = selected_event.id

    if request.method == "POST" and form.is_valid():
        event = form.cleaned_data["event"]
        code = form.cleaned_data["code"].strip().upper()
        now = timezone.now()
        if now < event.start_at:
            start_label = timezone.localtime(event.start_at).strftime("%b %d, %Y %I:%M %p")
            messages.error(request, f"Check-in not open yet. This event starts at {start_label}.")
            return redirect(f"{reverse('checkin_center')}?event={event.id}")
        if now > event.end_at:
            end_label = timezone.localtime(event.end_at).strftime("%b %d, %Y %I:%M %p")
            messages.error(request, f"Check-in closed. This event ended at {end_label}.")
            return redirect(f"{reverse('checkin_center')}?event={event.id}")

        rsvp = RSVP.objects.filter(event=event, checkin_code=code).select_related("user").first()
        if not rsvp:
            messages.error(request, "Invalid check-in code.")
            return redirect(f"{reverse('checkin_center')}?event={event.id}")
        if rsvp.status == RSVP.Status.CANCELLED:
            messages.error(request, "This attendee cancelled the RSVP.")
            return redirect(f"{reverse('checkin_center')}?event={event.id}")
        if rsvp.status == RSVP.Status.CHECKED_IN:
            messages.info(request, "Attendee already checked in.")
            return redirect(f"{reverse('checkin_center')}?event={event.id}")

        rsvp.status = RSVP.Status.CHECKED_IN
        rsvp.save(update_fields=["status", "updated_at"])
        CheckIn.objects.get_or_create(rsvp=rsvp, defaults={"checked_in_by": request.user})
        Notification.objects.create(
            user=rsvp.user,
            event=event,
            message=f"You were checked in for {event.title} and earned {event.engagement_credits} Engagement Credits.",
        )
        messages.success(request, f"Checked in {rsvp.user.get_full_name() or rsvp.user.username}.")
        return redirect(f"{reverse('checkin_center')}?event={event.id}")

    recent_checkins = (
        CheckIn.objects.filter(rsvp__event__in=events_qs)
        .select_related("rsvp", "rsvp__user", "rsvp__event", "checked_in_by")
        .order_by("-checked_in_at")
    )
    if selected_event:
        recent_checkins = recent_checkins.filter(rsvp__event=selected_event)
    recent_checkins = recent_checkins[:12]

    context = {
        "form": form,
        "recent_checkins": recent_checkins,
        "selected_event": selected_event,
    }
    return render(request, "events/checkin_center.html", context)


@login_required
@organizer_or_admin_required
def organizer_participants(request):
    events_qs = get_checkin_events_for_user(request.user)
    selected_event_id = (request.GET.get("event") or request.POST.get("event") or "").strip()
    selected_event = events_qs.filter(id=selected_event_id).first() if selected_event_id else None
    if not selected_event:
        selected_event = events_qs.first()

    if request.method == "POST":
        action = request.POST.get("action", "").strip()
        if action == "remove_participants":
            if not selected_event:
                messages.error(request, "No event selected.")
                return redirect("organizer_participants")

            selected_ids = [item.strip() for item in request.POST.getlist("remove_rsvp") if item.strip()]
            if not selected_ids:
                messages.info(request, "No participants selected.")
                return redirect(f"{reverse('organizer_participants')}?event={selected_event.id}")

            participant_qs = RSVP.objects.filter(
                id__in=selected_ids,
                event=selected_event,
                status__in=[RSVP.Status.REGISTERED, RSVP.Status.CHECKED_IN],
            ).select_related("user")
            count = participant_qs.count()
            if count == 0:
                messages.info(request, "No matching participants found.")
                return redirect(f"{reverse('organizer_participants')}?event={selected_event.id}")

            for rsvp in participant_qs:
                Notification.objects.create(
                    user=rsvp.user,
                    event=selected_event,
                    message=f"Your RSVP for {selected_event.title} was removed by organizer/admin.",
                )
            participant_qs.delete()
            messages.success(request, f"Removed {count} participant(s) from {selected_event.title}.")
            return redirect(f"{reverse('organizer_participants')}?event={selected_event.id}")

    participants = RSVP.objects.none()
    if selected_event:
        participants = (
            RSVP.objects.filter(
                event=selected_event,
                status__in=[RSVP.Status.REGISTERED, RSVP.Status.CHECKED_IN],
            )
            .select_related("user")
            .order_by("-created_at")
        )

    context = {
        "events_list": events_qs,
        "selected_event": selected_event,
        "participants": participants,
    }
    return render(request, "events/organizer_participants.html", context)


@login_required
@organizer_required
def organizer_event_checklist(request):
    events_qs = get_checkin_events_for_user(request.user)
    selected_event_id = (request.GET.get("event") or "").strip()

    selected_event = None
    if selected_event_id:
        selected_event = events_qs.filter(id=selected_event_id).first()
    if not selected_event:
        selected_event = events_qs.first()

    checkins_qs = CheckIn.objects.none()
    registered_total = 0
    checked_in_total = 0
    if selected_event:
        checkins_qs = (
            CheckIn.objects.filter(rsvp__event=selected_event)
            .select_related("rsvp", "rsvp__user", "checked_in_by")
            .order_by("-checked_in_at")
        )
        registered_total = RSVP.objects.filter(
            event=selected_event,
            status__in=[RSVP.Status.REGISTERED, RSVP.Status.CHECKED_IN],
        ).count()
        checked_in_total = RSVP.objects.filter(event=selected_event, status=RSVP.Status.CHECKED_IN).count()

    context = {
        "events_list": events_qs,
        "selected_event": selected_event,
        "checkins": checkins_qs,
        "registered_total": registered_total,
        "checked_in_total": checked_in_total,
    }
    return render(request, "events/event_checklist.html", context)
