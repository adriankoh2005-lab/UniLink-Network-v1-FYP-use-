from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db.models import Q
from django.utils import timezone

from events.models import DirectMessage, FriendRequest, Notification


def _safe_int(value, default_value, min_value=1):
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = default_value
    return max(min_value, parsed)


class Command(BaseCommand):
    help = "Clean old data for chats, notifications and handled friend requests."

    def add_arguments(self, parser):
        parser.add_argument(
            "--chat-days",
            type=int,
            default=_safe_int(getattr(settings, "CHAT_MESSAGE_RETENTION_DAYS", 180), 180),
            help="Delete chat messages older than this number of days.",
        )
        parser.add_argument(
            "--chat-max-per-pair",
            type=int,
            default=_safe_int(getattr(settings, "CHAT_MESSAGE_MAX_PER_PAIR", 300), 300),
            help="Keep only this many recent messages for each user pair.",
        )
        parser.add_argument(
            "--notification-days",
            type=int,
            default=_safe_int(getattr(settings, "READ_NOTIFICATION_RETENTION_DAYS", 60), 60),
            help="Delete read notifications older than this number of days.",
        )
        parser.add_argument(
            "--friend-request-days",
            type=int,
            default=90,
            help="Delete non-pending friend requests older than this number of days.",
        )

    def handle(self, *args, **options):
        now = timezone.now()
        chat_days = _safe_int(options["chat_days"], 180)
        chat_max_per_pair = _safe_int(options["chat_max_per_pair"], 300)
        notification_days = _safe_int(options["notification_days"], 60)
        friend_request_days = _safe_int(options["friend_request_days"], 90)

        chat_cutoff = now - timedelta(days=chat_days)
        old_chat_deleted, _ = DirectMessage.objects.filter(created_at__lt=chat_cutoff).delete()

        overflow_ids = []
        overflow_deleted_total = 0
        pair_counts = {}
        pair_qs = DirectMessage.objects.order_by("-created_at", "-id").values_list("id", "sender_id", "recipient_id")
        for message_id, sender_id, recipient_id in pair_qs.iterator(chunk_size=2000):
            pair_key = (sender_id, recipient_id) if sender_id < recipient_id else (recipient_id, sender_id)
            current_count = pair_counts.get(pair_key, 0) + 1
            pair_counts[pair_key] = current_count
            if current_count > chat_max_per_pair:
                overflow_ids.append(message_id)

            if len(overflow_ids) >= 2000:
                deleted_batch, _ = DirectMessage.objects.filter(id__in=overflow_ids).delete()
                overflow_deleted_total += deleted_batch
                overflow_ids = []

        if overflow_ids:
            deleted_batch, _ = DirectMessage.objects.filter(id__in=overflow_ids).delete()
            overflow_deleted_total += deleted_batch

        notification_cutoff = now - timedelta(days=notification_days)
        notifications_deleted, _ = Notification.objects.filter(
            is_read=True,
            created_at__lt=notification_cutoff,
        ).delete()

        friend_request_cutoff = now - timedelta(days=friend_request_days)
        friend_requests_deleted, _ = FriendRequest.objects.filter(
            ~Q(status=FriendRequest.Status.PENDING),
            updated_at__lt=friend_request_cutoff,
        ).delete()

        summary = (
            f"Cleanup complete: old chats={old_chat_deleted}, overflow chats={overflow_deleted_total}, "
            f"read notifications={notifications_deleted}, handled friend requests={friend_requests_deleted}."
        )
        self.stdout.write(self.style.SUCCESS(summary))
