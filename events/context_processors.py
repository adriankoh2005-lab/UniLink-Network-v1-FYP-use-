import calendar
from datetime import date, timedelta

from django.contrib.sessions.models import Session
from django.db.models import Q
from django.utils import timezone

from .navigation import get_sidebar_items
from .models import DirectMessage, Event, Friendship, Notification, RSVP, UserProfile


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


def get_quick_friends(user):
    links = Friendship.objects.filter(Q(user1=user) | Q(user2=user)).select_related("user1", "user2")
    online_user_ids = get_online_user_ids()
    rows = []
    for link in links:
        friend = link.user2 if link.user1_id == user.id else link.user1
        unread_count = DirectMessage.objects.filter(
            sender=friend,
            recipient=user,
            is_read=False,
            hidden_by_recipient=False,
            deleted_for_everyone=False,
        ).count()
        rows.append(
            {
                "user": friend,
                "is_online": friend.id in online_user_ids,
                "unread_count": unread_count,
                "has_unread": unread_count > 0,
            }
        )
    rows.sort(key=lambda row: row["user"].username.lower())
    return rows


def get_mini_calendar_payload(user, year=None, month=None):
    now_local = timezone.localtime()
    if year is None or month is None:
        year = now_local.year
        month = now_local.month
    else:
        try:
            year = int(year)
            month = int(month)
        except (TypeError, ValueError):
            year = now_local.year
            month = now_local.month
        if month < 1 or month > 12 or year < 1970 or year > 2100:
            year = now_local.year
            month = now_local.month

    month_start = date(year, month, 1)
    if month == 12:
        next_month_start = month_start.replace(year=year + 1, month=1, day=1)
    else:
        next_month_start = month_start.replace(month=month + 1, day=1)
    month_end = next_month_start - timedelta(days=1)

    user_rsvp_event_ids = set(RSVP.objects.filter(user=user).values_list("event_id", flat=True))
    events_qs = Event.objects.select_related("organizer").filter(
        start_at__date__lte=month_end,
        end_at__date__gte=month_start,
    )
    # Mini calendar is personal: only show events the current user is involved in.
    events_qs = events_qs.filter(Q(organizer=user) | Q(rsvps__user=user)).distinct()

    events_by_date = {}
    event_days = set()
    for event in events_qs:
        start_local = timezone.localtime(event.start_at)
        end_local = timezone.localtime(event.end_at)
        span_day = max(start_local.date(), month_start)
        end_day = min(end_local.date(), month_end)
        is_organizer = event.organizer_id == user.id
        is_participant = event.id in user_rsvp_event_ids
        if is_organizer and is_participant:
            relation = "Organizer + Participant"
        elif is_organizer:
            relation = "Organizer"
        else:
            relation = "Participant"

        while span_day <= end_day:
            iso_day = span_day.isoformat()
            day_number = span_day.day
            events_by_date.setdefault(iso_day, []).append(
                {
                    "title": event.title,
                    "venue": event.venue,
                    "organizer": event.organizer.username,
                    "relation": relation,
                    "start_at": start_local.strftime("%I:%M %p"),
                    "end_at": end_local.strftime("%I:%M %p"),
                    "involved_label": "Involved",
                }
            )
            event_days.add(day_number)
            span_day += timedelta(days=1)

    month_label = month_start.strftime("%B, %Y")
    weeks = calendar.Calendar(firstweekday=6).monthdayscalendar(year, month)
    today_day = now_local.day if (year == now_local.year and month == now_local.month) else 0
    return {
        "mini_calendar_year": year,
        "mini_calendar_month": month,
        "mini_calendar_month_label": month_label,
        "mini_calendar_month_value": f"{year}-{month:02d}",
        "mini_calendar_weeks": weeks,
        "mini_calendar_event_days": sorted(event_days),
        "mini_calendar_events_by_date": events_by_date,
        "mini_calendar_today_day": today_day,
    }


def user_flags(request):
    is_organizer_user = False
    unread_notifications = 0
    quick_friends = []
    mini_calendar = {
        "mini_calendar_year": 0,
        "mini_calendar_month": 0,
        "mini_calendar_month_label": "",
        "mini_calendar_month_value": "",
        "mini_calendar_weeks": [],
        "mini_calendar_event_days": [],
        "mini_calendar_events_by_date": {},
        "mini_calendar_today_day": 0,
    }
    if request.user.is_authenticated:
        profile = getattr(request.user, "profile", None)
        is_organizer_user = request.user.is_superuser or bool(profile and profile.is_organizer)
        unread_notifications = Notification.objects.filter(user=request.user, is_read=False).count()
        quick_friends = get_quick_friends(request.user)
        mini_calendar = get_mini_calendar_payload(request.user)
    sidebar_items = get_sidebar_items(request, unread_notifications=unread_notifications)
    return {
        "is_organizer_user": is_organizer_user,
        "unread_notifications": unread_notifications,
        "sidebar_items": sidebar_items,
        "quick_friends": quick_friends,
        **mini_calendar,
    }
