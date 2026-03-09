from datetime import timedelta
import json

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib.sessions.models import Session
from django.db.models import Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST
from django.utils import timezone

from .forms import AddFriendForm, DirectMessageForm
from .models import DirectMessage, FriendRequest, Friendship, Notification

CHAT_MAX_BODY_LENGTH = 1200
CHAT_DELETED_PLACEHOLDER = "This message was deleted."

def _read_json_dict_from_request(request):
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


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

