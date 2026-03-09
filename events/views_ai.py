from difflib import SequenceMatcher
import json
import re

from django.http import JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_POST

from .models import UserProfile

AI_OPTIONS_MAX = 8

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

