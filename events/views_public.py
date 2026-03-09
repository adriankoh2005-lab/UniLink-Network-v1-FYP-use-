from datetime import date, timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q, Sum
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET

from .context_processors import get_mini_calendar_payload
from .forms import ProfileUpdateForm, SignUpForm, UserUpdateForm
from .models import Event, Notification, RSVP, Tag, UserProfile
from .views_access import student_required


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
