import secrets
import string

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Count, Q
from django.utils import timezone
from django.utils.text import slugify


class UserProfile(models.Model):
    class Role(models.TextChoices):
        STUDENT = "student", "Student"
        ORGANIZER = "organizer", "Organizer"
        ADMIN = "admin", "Admin"
        TEST = "test", "Test"

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.STUDENT)
    department = models.CharField(max_length=120, blank=True)
    sidebar_hidden_keys = models.JSONField(default=list, blank=True)
    last_seen = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} ({self.role})"

    @property
    def is_organizer(self):
        return self.role in {self.Role.ORGANIZER, self.Role.TEST}


class EventQuerySet(models.QuerySet):
    def published(self):
        return self.filter(is_published=True)

    def upcoming(self):
        return self.filter(end_at__gte=timezone.now()).order_by("start_at")

    def with_metrics(self):
        return self.annotate(
            registered_count=Count(
                "rsvps",
                filter=Q(rsvps__status=RSVP.Status.REGISTERED),
                distinct=True,
            ),
            checked_in_count=Count(
                "rsvps",
                filter=Q(rsvps__status=RSVP.Status.CHECKED_IN),
                distinct=True,
            ),
        )


class Tag(models.Model):
    name = models.CharField(max_length=50, unique=True)
    slug = models.SlugField(max_length=60, unique=True, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name)[:50] or "tag"
            candidate = base
            index = 2
            while Tag.objects.filter(slug=candidate).exclude(pk=self.pk).exists():
                candidate = f"{base}-{index}"
                index += 1
            self.slug = candidate
        super().save(*args, **kwargs)


class Event(models.Model):
    class Category(models.TextChoices):
        WORKSHOP = "workshop", "Workshop"
        COMPETITION = "competition", "Competition"
        TALK = "talk", "Talk"
        CLUB = "club", "Club Activity"
        SPORTS = "sports", "Sports"
        OTHER = "other", "Other"

    title = models.CharField(max_length=180)
    slug = models.SlugField(max_length=200, unique=True, blank=True)
    summary = models.CharField(max_length=280)
    description = models.TextField()
    bring_items = models.TextField(blank=True, default="")
    engagement_credits = models.PositiveIntegerField(default=10)
    category = models.CharField(max_length=30, choices=Category.choices, default=Category.OTHER)
    venue = models.CharField(max_length=200)
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    capacity = models.PositiveIntegerField(default=50)
    banner_url = models.URLField(blank=True)
    tags = models.ManyToManyField(Tag, related_name="events", blank=True)
    organizer = models.ForeignKey(User, on_delete=models.CASCADE, related_name="organized_events")
    is_published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = EventQuerySet.as_manager()

    class Meta:
        ordering = ["start_at"]

    def __str__(self):
        return self.title

    def clean(self):
        if self.end_at and self.start_at and self.end_at <= self.start_at:
            raise ValidationError("Event end time must be later than start time.")

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.title)[:180] or "event"
            candidate = base
            index = 2
            while Event.objects.filter(slug=candidate).exclude(pk=self.pk).exists():
                candidate = f"{base}-{index}"
                index += 1
            self.slug = candidate
        super().save(*args, **kwargs)

    @property
    def is_full(self):
        return self.active_rsvp_count >= self.capacity

    @property
    def active_rsvp_count(self):
        return self.rsvps.filter(status=RSVP.Status.REGISTERED).count()

    @property
    def spots_left(self):
        remaining = self.capacity - self.active_rsvp_count
        return max(0, remaining)

    def can_manage(self, user):
        if not user.is_authenticated:
            return False
        if user.is_superuser:
            return True
        profile = getattr(user, "profile", None)
        return self.organizer_id == user.id and bool(profile and profile.is_organizer)


class RSVP(models.Model):
    class Status(models.TextChoices):
        REGISTERED = "registered", "Registered"
        CANCELLED = "cancelled", "Cancelled"
        CHECKED_IN = "checked_in", "Checked In"

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="rsvps")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="rsvps")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.REGISTERED)
    checkin_code = models.CharField(max_length=12, unique=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["event", "user"], name="unique_event_rsvp"),
        ]
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user.username} - {self.event.title}"

    def save(self, *args, **kwargs):
        if not self.checkin_code:
            alphabet = string.ascii_uppercase + string.digits
            while True:
                token = "".join(secrets.choice(alphabet) for _ in range(10))
                if not RSVP.objects.filter(checkin_code=token).exists():
                    self.checkin_code = token
                    break
        super().save(*args, **kwargs)

    @property
    def is_active(self):
        return self.status in {self.Status.REGISTERED, self.Status.CHECKED_IN}


class CheckIn(models.Model):
    rsvp = models.OneToOneField(RSVP, on_delete=models.CASCADE, related_name="checkin")
    checked_in_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="checkins_done",
    )
    checked_in_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-checked_in_at"]

    def __str__(self):
        return f"Check-in: {self.rsvp.user.username} at {self.rsvp.event.title}"


class Notification(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="notifications")
    message = models.CharField(max_length=255)
    event = models.ForeignKey(
        Event,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="notifications",
    )
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.message


class Friendship(models.Model):
    user1 = models.ForeignKey(User, on_delete=models.CASCADE, related_name="friendships_one")
    user2 = models.ForeignKey(User, on_delete=models.CASCADE, related_name="friendships_two")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user1", "user2"], name="unique_friendship_pair"),
        ]
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user1.username} <-> {self.user2.username}"

    def clean(self):
        if self.user1_id == self.user2_id:
            raise ValidationError("A user cannot friend themselves.")

    def save(self, *args, **kwargs):
        if self.user1_id and self.user2_id and self.user1_id > self.user2_id:
            self.user1_id, self.user2_id = self.user2_id, self.user1_id
        self.full_clean()
        super().save(*args, **kwargs)

    @classmethod
    def are_friends(cls, user_a, user_b):
        if not user_a or not user_b:
            return False
        left, right = sorted([user_a.id, user_b.id])
        return cls.objects.filter(user1_id=left, user2_id=right).exists()

    @classmethod
    def add_friendship(cls, user_a, user_b):
        left, right = sorted([user_a.id, user_b.id])
        friendship, _ = cls.objects.get_or_create(user1_id=left, user2_id=right)
        return friendship


class FriendRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACCEPTED = "accepted", "Accepted"
        DECLINED = "declined", "Declined"
        CANCELLED = "cancelled", "Cancelled"

    sender = models.ForeignKey(User, on_delete=models.CASCADE, related_name="sent_friend_requests")
    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name="received_friend_requests")
    message = models.CharField(max_length=255)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    responded_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.sender.username} -> {self.recipient.username} ({self.status})"

    @staticmethod
    def build_default_message(sender):
        sender_name = sender.get_full_name().strip() or sender.username
        return f"Hi, I'm {sender_name}. Let's connect."

class DirectMessage(models.Model):
    sender = models.ForeignKey(User, on_delete=models.CASCADE, related_name="sent_messages")
    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name="received_messages")
    body = models.TextField(max_length=1200)
    is_read = models.BooleanField(default=False)
    hidden_by_sender = models.BooleanField(default=False)
    hidden_by_recipient = models.BooleanField(default=False)
    deleted_for_everyone = models.BooleanField(default=False)
    edited_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.sender.username} -> {self.recipient.username}"
