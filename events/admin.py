from django.contrib import admin

from .models import CheckIn, DirectMessage, Event, Friendship, Notification, RSVP, Tag, UserProfile


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "department", "created_at")
    list_filter = ("role",)
    search_fields = ("user__username", "user__email", "department")


class RSVPInline(admin.TabularInline):
    model = RSVP
    extra = 0
    readonly_fields = ("created_at", "updated_at", "checkin_code")


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "category",
        "start_at",
        "end_at",
        "capacity",
        "is_published",
        "organizer",
    )
    list_filter = ("category", "is_published")
    search_fields = ("title", "summary", "venue", "organizer__username")
    prepopulated_fields = {"slug": ("title",)}
    filter_horizontal = ("tags",)
    inlines = [RSVPInline]


@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    list_display = ("name", "slug")
    search_fields = ("name", "slug")


@admin.register(RSVP)
class RSVPAdmin(admin.ModelAdmin):
    list_display = ("event", "user", "status", "checkin_code", "created_at")
    list_filter = ("status",)
    search_fields = ("event__title", "user__username", "checkin_code")


@admin.register(CheckIn)
class CheckInAdmin(admin.ModelAdmin):
    list_display = ("rsvp", "checked_in_by", "checked_in_at")
    search_fields = ("rsvp__event__title", "rsvp__user__username")


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("user", "message", "event", "is_read", "created_at")
    list_filter = ("is_read",)
    search_fields = ("user__username", "message", "event__title")


@admin.register(Friendship)
class FriendshipAdmin(admin.ModelAdmin):
    list_display = ("user1", "user2", "created_at")
    search_fields = ("user1__username", "user2__username")


@admin.register(DirectMessage)
class DirectMessageAdmin(admin.ModelAdmin):
    list_display = ("sender", "recipient", "is_read", "created_at")
    list_filter = ("is_read",)
    search_fields = ("sender__username", "recipient__username", "body")
