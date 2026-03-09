from datetime import datetime

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from .forms import CheckInForm, EventForm, SidebarPreferencesForm
from .models import CheckIn, Event, Notification, RSVP, UserProfile
from .views_access import admin_required, organizer_or_admin_required, organizer_required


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
