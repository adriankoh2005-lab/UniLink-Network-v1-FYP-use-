from datetime import timedelta

from django.contrib.auth.models import AnonymousUser, User
from django.core.management import call_command
from django.db.models import Q
from django.test import Client, TestCase
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from .forms import SidebarPreferencesForm
from .navigation import get_sidebar_items
from .models import CheckIn, DirectMessage, Event, FriendRequest, Friendship, Notification, RSVP, UserProfile


class EventFlowTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.organizer = User.objects.create_user(
            username="org1",
            email="org1@example.com",
            password="StrongPass123!",
        )
        organizer_profile = self.organizer.profile
        organizer_profile.role = UserProfile.Role.ORGANIZER
        organizer_profile.save(update_fields=["role"])

        self.student = User.objects.create_user(
            username="student1",
            email="student1@example.com",
            password="StrongPass123!",
        )
        self.admin_user = User.objects.create_user(
            username="admin1",
            email="admin1@example.com",
            password="StrongPass123!",
        )
        admin_profile = self.admin_user.profile
        admin_profile.role = UserProfile.Role.ADMIN
        admin_profile.save(update_fields=["role"])
        self.test_user = User.objects.create_user(
            username="test1",
            email="test1@example.com",
            password="StrongPass123!",
        )
        test_profile = self.test_user.profile
        test_profile.role = UserProfile.Role.TEST
        test_profile.save(update_fields=["role"])
        self.event = Event.objects.create(
            title="AI Bootcamp",
            summary="Practical AI workshop",
            description="Hands-on workshop",
            category=Event.Category.WORKSHOP,
            venue="Lab A",
            start_at=timezone.now() + timedelta(days=2),
            end_at=timezone.now() + timedelta(days=2, hours=2),
            capacity=1,
            organizer=self.organizer,
            is_published=True,
        )

    def test_student_can_register_and_cancel_rsvp(self):
        self.client.login(username="student1", password="StrongPass123!")
        register_url = reverse("rsvp_action", kwargs={"slug": self.event.slug})

        response = self.client.post(register_url, {"action": "register"})
        self.assertEqual(response.status_code, 302)
        rsvp = RSVP.objects.get(event=self.event, user=self.student)
        self.assertEqual(rsvp.status, RSVP.Status.REGISTERED)

        response = self.client.post(register_url, {"action": "cancel"})
        self.assertEqual(response.status_code, 302)
        rsvp.refresh_from_db()
        self.assertEqual(rsvp.status, RSVP.Status.CANCELLED)

    def test_event_capacity_blocks_second_registration(self):
        second_student = User.objects.create_user(
            username="student2",
            email="student2@example.com",
            password="StrongPass123!",
        )
        RSVP.objects.create(event=self.event, user=self.student, status=RSVP.Status.REGISTERED)

        self.client.login(username="student2", password="StrongPass123!")
        register_url = reverse("rsvp_action", kwargs={"slug": self.event.slug})
        response = self.client.post(register_url, {"action": "register"})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(
            RSVP.objects.filter(
                event=self.event,
                user=second_student,
                status=RSVP.Status.REGISTERED,
            ).exists()
        )

    def test_dashboard_requires_organizer_role(self):
        self.client.login(username="student1", password="StrongPass123!")
        response = self.client.get(reverse("organizer_dashboard"))
        self.assertEqual(response.status_code, 404)

    def test_profile_page_updates_user_and_department(self):
        self.client.login(username="student1", password="StrongPass123!")
        response = self.client.post(
            reverse("profile"),
            {
                "username": "student1",
                "first_name": "Student",
                "last_name": "One",
                "email": "updated_student1@example.com",
                "department": "Computer Science",
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.student.refresh_from_db()
        self.assertEqual(self.student.email, "updated_student1@example.com")
        self.assertEqual(self.student.profile.department, "Computer Science")

    def test_sidebar_preferences_hides_selected_item(self):
        self.client.login(username="student1", password="StrongPass123!")
        form = SidebarPreferencesForm(user=self.student)
        post_data = {key: "on" for key in form.fields.keys() if key != "my_rsvps"}
        response = self.client.post(reverse("sidebar_preferences"), post_data, follow=True)
        self.assertEqual(response.status_code, 200)
        self.student.profile.refresh_from_db()
        self.assertIn("my_rsvps", self.student.profile.sidebar_hidden_keys)
        self.assertNotIn("home", self.student.profile.sidebar_hidden_keys)

    def test_admin_panel_access_control(self):
        self.client.login(username="student1", password="StrongPass123!")
        response = self.client.get(reverse("admin_panel"))
        self.assertEqual(response.status_code, 404)

        self.client.login(username="admin1", password="StrongPass123!")
        response = self.client.get(reverse("admin_panel"))
        self.assertEqual(response.status_code, 200)

    def test_admin_panel_post_updates_role_and_email(self):
        self.client.login(username="admin1", password="StrongPass123!")
        users = User.objects.select_related("profile").order_by("id")
        post_data = {"action": "update_users"}
        for user_obj in users:
            post_data[f"user_{user_obj.id}_email"] = user_obj.email or f"{user_obj.username}@example.com"
            post_data[f"user_{user_obj.id}_role"] = user_obj.profile.role

        post_data[f"user_{self.student.id}_email"] = "student1.new@gmail.com"
        post_data[f"user_{self.student.id}_role"] = UserProfile.Role.ORGANIZER

        response = self.client.post(reverse("admin_panel"), post_data, follow=True)
        self.assertEqual(response.status_code, 200)
        self.student.refresh_from_db()
        self.assertEqual(self.student.email, "student1.new@gmail.com")
        self.assertEqual(self.student.profile.role, UserProfile.Role.ORGANIZER)

    def test_admin_panel_can_create_user_with_role_and_department(self):
        self.client.login(username="admin1", password="StrongPass123!")
        post_data = {
            "action": "create_user",
            "new_username": "newuser1",
            "new_email": "newuser1@example.com",
            "new_password": "pass1234",
            "new_role": UserProfile.Role.STUDENT,
            "new_first_name": "New",
            "new_last_name": "User",
            "new_department": "Computer Science",
            "admin_password": "StrongPass123!",
        }
        response = self.client.post(reverse("admin_panel"), post_data, follow=True)
        self.assertEqual(response.status_code, 200)
        created = User.objects.get(username="newuser1")
        self.assertEqual(created.email, "newuser1@example.com")
        self.assertEqual(created.profile.role, UserProfile.Role.STUDENT)
        self.assertEqual(created.profile.department, "Computer Science")

    def test_admin_panel_create_user_requires_correct_admin_password(self):
        self.client.login(username="admin1", password="StrongPass123!")
        post_data = {
            "action": "create_user",
            "new_username": "blockeduser",
            "new_email": "blockeduser@example.com",
            "new_password": "pass1234",
            "new_role": UserProfile.Role.STUDENT,
            "admin_password": "wrong-password",
        }
        response = self.client.post(reverse("admin_panel"), post_data, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="blockeduser").exists())

    def test_admin_panel_post_updates_event_details(self):
        self.client.login(username="admin1", password="StrongPass123!")
        post_data = {
            "action": "update_events",
            f"event_{self.event.id}_title": "AI Bootcamp Advanced",
            f"event_{self.event.id}_venue": "Lab B",
            f"event_{self.event.id}_category": Event.Category.TALK,
            f"event_{self.event.id}_start_at": self.event.start_at.strftime("%Y-%m-%dT%H:%M"),
            f"event_{self.event.id}_end_at": self.event.end_at.strftime("%Y-%m-%dT%H:%M"),
            f"event_{self.event.id}_capacity": "40",
            f"event_{self.event.id}_is_published": "on",
        }
        response = self.client.post(reverse("admin_panel"), post_data, follow=True)
        self.assertEqual(response.status_code, 200)
        self.event.refresh_from_db()
        self.assertEqual(self.event.title, "AI Bootcamp Advanced")
        self.assertEqual(self.event.venue, "Lab B")
        self.assertEqual(self.event.category, Event.Category.TALK)
        self.assertEqual(self.event.capacity, 40)

    def test_dashboard_and_profile_always_visible_in_sidebar(self):
        self.student.profile.sidebar_hidden_keys = ["dashboard", "profile"]
        self.student.profile.save(update_fields=["sidebar_hidden_keys"])

        class DummyRequest:
            pass

        request = DummyRequest()
        request.user = self.student
        request.path = "/"

        items = get_sidebar_items(request, unread_notifications=0)
        keys = {item["key"] for item in items}
        self.assertIn("dashboard", keys)
        self.assertIn("profile", keys)

    def test_role_portal_access_rules(self):
        self.client.login(username="student1", password="StrongPass123!")
        self.assertEqual(self.client.get(reverse("student_portal")).status_code, 200)
        self.assertEqual(self.client.get(reverse("organizer_portal")).status_code, 404)
        self.assertEqual(self.client.get(reverse("organizer_participants")).status_code, 404)

        self.client.login(username="org1", password="StrongPass123!")
        self.assertEqual(self.client.get(reverse("organizer_portal")).status_code, 200)
        self.assertEqual(self.client.get(reverse("student_portal")).status_code, 404)
        self.assertEqual(self.client.get(reverse("organizer_participants")).status_code, 200)

        self.client.login(username="admin1", password="StrongPass123!")
        self.assertEqual(self.client.get(reverse("organizer_portal")).status_code, 404)
        self.assertEqual(self.client.get(reverse("student_portal")).status_code, 404)
        self.assertEqual(self.client.get(reverse("organizer_participants")).status_code, 200)

        self.client.login(username="test1", password="StrongPass123!")
        self.assertEqual(self.client.get(reverse("organizer_portal")).status_code, 200)
        self.assertEqual(self.client.get(reverse("student_portal")).status_code, 200)
        self.assertEqual(self.client.get(reverse("organizer_participants")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin_panel")).status_code, 200)

    def test_test_role_gets_all_sidebar_items(self):
        class DummyRequest:
            pass

        request = DummyRequest()
        request.user = self.test_user
        request.path = "/"
        items = get_sidebar_items(request, unread_notifications=0)
        keys = {item["key"] for item in items}
        self.assertIn("student_portal", keys)
        self.assertIn("organizer_portal", keys)
        self.assertIn("organizer_dashboard", keys)
        self.assertIn("checkin_center", keys)
        self.assertIn("organizer_participants", keys)
        self.assertIn("organizer_event_checklist", keys)
        self.assertIn("admin_panel", keys)

    def test_admin_sidebar_does_not_include_student_or_organizer_only_pages(self):
        class DummyRequest:
            pass

        request = DummyRequest()
        request.user = self.admin_user
        request.path = "/"
        items = get_sidebar_items(request, unread_notifications=0)
        keys = {item["key"] for item in items}
        self.assertNotIn("student_portal", keys)
        self.assertNotIn("organizer_portal", keys)
        self.assertNotIn("organizer_dashboard", keys)
        self.assertNotIn("checkin_center", keys)
        self.assertNotIn("organizer_event_checklist", keys)
        self.assertIn("organizer_participants", keys)

    def test_help_page_accessible_and_contains_guides(self):
        response = self.client.get(reverse("help_page"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Help Center")
        self.assertContains(response, "Page Guides")
        self.assertContains(response, "Function Guides")
        self.assertContains(response, "Need more help? Click here")

    def test_sidebar_includes_help_item_for_guest_and_authenticated(self):
        class DummyRequest:
            pass

        guest_request = DummyRequest()
        guest_request.user = AnonymousUser()
        guest_request.path = "/help/"
        guest_items = get_sidebar_items(guest_request, unread_notifications=0)
        guest_keys = {item["key"] for item in guest_items}
        self.assertIn("help", guest_keys)
        guest_help = next(item for item in guest_items if item["key"] == "help")
        self.assertTrue(guest_help["is_active"])

        auth_request = DummyRequest()
        auth_request.user = self.student
        auth_request.path = "/help/"
        auth_items = get_sidebar_items(auth_request, unread_notifications=0)
        auth_keys = {item["key"] for item in auth_items}
        self.assertIn("help", auth_keys)

    def test_friend_add_and_chat_flow(self):
        self.client.login(username="student1", password="StrongPass123!")
        response = self.client.post(
            reverse("friends"),
            {"action": "send_request", "username": "org1", "request_message": "Hi org1, let's connect."},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        request_obj = FriendRequest.objects.filter(sender=self.student, recipient=self.organizer).first()
        self.assertIsNotNone(request_obj)
        self.assertEqual(request_obj.status, FriendRequest.Status.PENDING)

        organizer_client = Client()
        organizer_client.login(username="org1", password="StrongPass123!")
        response = organizer_client.post(
            reverse("notifications"),
            {
                "action": "respond_friend_request",
                "friend_request_id": request_obj.id,
                "decision": "accept",
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Friendship.are_friends(self.student, self.organizer))

        response = self.client.post(
            reverse("chat_room", kwargs={"username": "org1"}),
            {"body": "Hello organizer"},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            DirectMessage.objects.filter(
                sender=self.student,
                recipient=self.organizer,
                body="Hello organizer",
            ).exists()
        )

    def test_friend_online_status_uses_active_session(self):
        Friendship.add_friendship(self.student, self.organizer)
        self.client.login(username="student1", password="StrongPass123!")

        # No active login session for organizer in this client flow, so should be offline.
        response = self.client.get(reverse("friends"))
        self.assertEqual(response.status_code, 200)
        row = next(item for item in response.context["friends"] if item["user"].id == self.organizer.id)
        self.assertFalse(row["is_online"])

        # Separate active session for organizer should make organizer appear online.
        organizer_client = Client()
        organizer_client.login(username="org1", password="StrongPass123!")
        response = self.client.get(reverse("friends"))
        row = next(item for item in response.context["friends"] if item["user"].id == self.organizer.id)
        self.assertTrue(row["is_online"])

    def test_friend_request_default_message_when_empty(self):
        self.client.login(username="student1", password="StrongPass123!")
        response = self.client.post(
            reverse("friends"),
            {"action": "send_request", "username": "org1", "request_message": ""},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        request_obj = FriendRequest.objects.filter(sender=self.student, recipient=self.organizer).first()
        self.assertIsNotNone(request_obj)
        self.assertIn("Hi, I'm", request_obj.message)

    def test_friend_request_decline_flow(self):
        FriendRequest.objects.create(
            sender=self.student,
            recipient=self.organizer,
            message="Hi organizer",
            status=FriendRequest.Status.PENDING,
        )
        request_obj = FriendRequest.objects.get(sender=self.student, recipient=self.organizer)

        organizer_client = Client()
        organizer_client.login(username="org1", password="StrongPass123!")
        response = organizer_client.post(
            reverse("notifications"),
            {
                "action": "respond_friend_request",
                "friend_request_id": request_obj.id,
                "decision": "decline",
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        request_obj.refresh_from_db()
        self.assertEqual(request_obj.status, FriendRequest.Status.DECLINED)
        self.assertFalse(Friendship.are_friends(self.student, self.organizer))

    def test_friend_detail_access(self):
        Friendship.add_friendship(self.student, self.organizer)
        self.client.login(username="student1", password="StrongPass123!")
        response = self.client.get(reverse("friend_detail", kwargs={"username": "org1"}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "org1")

        response = self.client.get(reverse("friend_detail", kwargs={"username": "admin1"}))
        self.assertEqual(response.status_code, 404)

    def test_chat_dock_api_friends_and_messages(self):
        Friendship.add_friendship(self.student, self.organizer)
        self.client.login(username="student1", password="StrongPass123!")
        DirectMessage.objects.create(sender=self.organizer, recipient=self.student, body="Ping from organizer")

        friends_response = self.client.get(reverse("chat_friends_api"))
        self.assertEqual(friends_response.status_code, 200)
        friends_payload = friends_response.json()
        self.assertEqual(friends_payload["friends"][0]["username"], "org1")
        self.assertEqual(friends_payload["friends"][0]["unread_count"], 1)

        messages_response = self.client.get(reverse("chat_messages_api", kwargs={"username": "org1"}))
        self.assertEqual(messages_response.status_code, 200)
        messages_payload = messages_response.json()
        self.assertEqual(len(messages_payload["messages"]), 1)
        self.assertEqual(messages_payload["messages"][0]["body"], "Ping from organizer")

    def test_chat_dock_send_api_creates_message(self):
        Friendship.add_friendship(self.student, self.organizer)
        self.client.login(username="student1", password="StrongPass123!")

        response = self.client.post(
            reverse("chat_send_api", kwargs={"username": "org1"}),
            data='{\"body\":\"Hello from dock\"}',
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            DirectMessage.objects.filter(
                sender=self.student,
                recipient=self.organizer,
                body="Hello from dock",
            ).exists()
        )

    def test_calendar_page_shows_student_related_events(self):
        RSVP.objects.create(event=self.event, user=self.student, status=RSVP.Status.REGISTERED)
        self.client.login(username="student1", password="StrongPass123!")

        response = self.client.get(reverse("calendar"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["rows"]), 1)
        row = response.context["rows"][0]
        self.assertEqual(row["event"].id, self.event.id)
        self.assertEqual(row["relation"], "Participant")
        self.assertTrue(response.context["calendar_events"])
        self.assertEqual(response.context["calendar_events"][0]["title"], self.event.title)
        self.assertEqual(response.context["calendar_events"][0]["involved_label"], "Involved")

    def test_calendar_page_shows_organizer_related_events(self):
        self.client.login(username="org1", password="StrongPass123!")
        response = self.client.get(reverse("calendar"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["rows"]), 1)
        row = response.context["rows"][0]
        self.assertEqual(row["event"].id, self.event.id)
        self.assertEqual(row["relation"], "Organizer")

    def test_organizer_portal_post_updates_manageable_event(self):
        self.client.login(username="org1", password="StrongPass123!")
        post_data = {
            "action": "update_events",
            f"event_{self.event.id}_title": "AI Bootcamp Updated",
            f"event_{self.event.id}_venue": self.event.venue,
            f"event_{self.event.id}_category": self.event.category,
            f"event_{self.event.id}_start_at": self.event.start_at.strftime("%Y-%m-%dT%H:%M"),
            f"event_{self.event.id}_end_at": self.event.end_at.strftime("%Y-%m-%dT%H:%M"),
            f"event_{self.event.id}_capacity": str(self.event.capacity),
            f"event_{self.event.id}_is_published": "on",
        }
        response = self.client.post(reverse("organizer_portal"), post_data, follow=True)
        self.assertEqual(response.status_code, 200)
        self.event.refresh_from_db()
        self.assertEqual(self.event.title, "AI Bootcamp Updated")

    def test_organizer_portal_post_ignores_unmanageable_event(self):
        self.client.login(username="test1", password="StrongPass123!")
        original_title = self.event.title
        post_data = {
            "action": "update_events",
            f"event_{self.event.id}_title": "Should Not Apply",
            f"event_{self.event.id}_venue": self.event.venue,
            f"event_{self.event.id}_category": self.event.category,
            f"event_{self.event.id}_start_at": self.event.start_at.strftime("%Y-%m-%dT%H:%M"),
            f"event_{self.event.id}_end_at": self.event.end_at.strftime("%Y-%m-%dT%H:%M"),
            f"event_{self.event.id}_capacity": str(self.event.capacity),
            f"event_{self.event.id}_is_published": "on",
        }
        response = self.client.post(reverse("organizer_portal"), post_data, follow=True)
        self.assertEqual(response.status_code, 200)
        self.event.refresh_from_db()
        self.assertEqual(self.event.title, original_title)

    def test_checkin_center_shows_checked_in_attendee_and_event(self):
        now = timezone.now()
        self.event.start_at = now - timedelta(minutes=30)
        self.event.end_at = now + timedelta(hours=1)
        self.event.save(update_fields=["start_at", "end_at"])

        rsvp = RSVP.objects.create(event=self.event, user=self.student, status=RSVP.Status.REGISTERED)
        self.client.login(username="org1", password="StrongPass123!")
        response = self.client.post(
            reverse("checkin_center"),
            {"event": str(self.event.id), "code": rsvp.checkin_code},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        rsvp.refresh_from_db()
        self.assertEqual(rsvp.status, RSVP.Status.CHECKED_IN)
        self.assertTrue(CheckIn.objects.filter(rsvp=rsvp).exists())
        self.assertContains(response, self.event.title)
        self.assertContains(response, self.student.username)

    def test_checkin_center_blocks_checkin_outside_event_time(self):
        self.event.start_at = timezone.now() + timedelta(hours=2)
        self.event.end_at = timezone.now() + timedelta(hours=4)
        self.event.save(update_fields=["start_at", "end_at"])

        rsvp = RSVP.objects.create(event=self.event, user=self.student, status=RSVP.Status.REGISTERED)
        self.client.login(username="org1", password="StrongPass123!")
        response = self.client.post(
            reverse("checkin_center"),
            {"event": str(self.event.id), "code": rsvp.checkin_code},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        rsvp.refresh_from_db()
        self.assertEqual(rsvp.status, RSVP.Status.REGISTERED)
        self.assertFalse(CheckIn.objects.filter(rsvp=rsvp).exists())
        self.assertContains(response, "Check-in not open yet.")

    def test_student_portal_shows_engagement_credits_progress(self):
        self.event.engagement_credits = 15
        self.event.save(update_fields=["engagement_credits"])
        RSVP.objects.create(event=self.event, user=self.student, status=RSVP.Status.CHECKED_IN)

        self.client.login(username="student1", password="StrongPass123!")
        response = self.client.get(reverse("student_portal"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "15 / 100")

    def test_organizer_participants_remove_selected_rsvps(self):
        rsvp_one = RSVP.objects.create(event=self.event, user=self.student, status=RSVP.Status.REGISTERED)
        student_two = User.objects.create_user(
            username="student4",
            email="student4@example.com",
            password="StrongPass123!",
        )
        rsvp_two = RSVP.objects.create(event=self.event, user=student_two, status=RSVP.Status.REGISTERED)

        self.client.login(username="org1", password="StrongPass123!")
        response = self.client.post(
            reverse("organizer_participants"),
            {
                "action": "remove_participants",
                "event": str(self.event.id),
                "remove_rsvp": [str(rsvp_one.id)],
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(RSVP.objects.filter(id=rsvp_one.id).exists())
        self.assertTrue(RSVP.objects.filter(id=rsvp_two.id).exists())

    def test_organizer_event_checklist_filters_by_selected_event(self):
        student_two = User.objects.create_user(
            username="student3",
            email="student3@example.com",
            password="StrongPass123!",
        )
        event_two = Event.objects.create(
            title="Data Night",
            summary="Data workshop",
            description="Data details",
            category=Event.Category.TALK,
            venue="Lab B",
            start_at=timezone.now() + timedelta(days=3),
            end_at=timezone.now() + timedelta(days=3, hours=2),
            capacity=50,
            organizer=self.organizer,
            is_published=True,
        )
        rsvp_one = RSVP.objects.create(event=self.event, user=self.student, status=RSVP.Status.CHECKED_IN)
        rsvp_two = RSVP.objects.create(event=event_two, user=student_two, status=RSVP.Status.CHECKED_IN)
        CheckIn.objects.create(rsvp=rsvp_one, checked_in_by=self.organizer)
        CheckIn.objects.create(rsvp=rsvp_two, checked_in_by=self.organizer)

        self.client.login(username="org1", password="StrongPass123!")
        response = self.client.get(reverse("organizer_event_checklist"), {"event": str(event_two.id)})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Data Night")
        self.assertContains(response, "student3")
        self.assertNotContains(response, "student1")

    def test_home_shows_nearest_upcoming_four_events(self):
        now = timezone.now()
        Event.objects.create(
            title="Soonest Event",
            summary="Soonest",
            description="Soonest",
            category=Event.Category.TALK,
            venue="Hall 1",
            start_at=now + timedelta(days=1),
            end_at=now + timedelta(days=1, hours=2),
            capacity=20,
            organizer=self.organizer,
            is_published=True,
        )
        Event.objects.create(
            title="Third Event",
            summary="Third",
            description="Third",
            category=Event.Category.CLUB,
            venue="Hall 2",
            start_at=now + timedelta(days=3),
            end_at=now + timedelta(days=3, hours=2),
            capacity=20,
            organizer=self.organizer,
            is_published=True,
        )
        Event.objects.create(
            title="Fourth Event",
            summary="Fourth",
            description="Fourth",
            category=Event.Category.SPORTS,
            venue="Hall 3",
            start_at=now + timedelta(days=4),
            end_at=now + timedelta(days=4, hours=2),
            capacity=20,
            organizer=self.organizer,
            is_published=True,
        )
        Event.objects.create(
            title="Fifth Event",
            summary="Fifth",
            description="Fifth",
            category=Event.Category.OTHER,
            venue="Hall 4",
            start_at=now + timedelta(days=5),
            end_at=now + timedelta(days=5, hours=2),
            capacity=20,
            organizer=self.organizer,
            is_published=True,
        )
        Event.objects.create(
            title="Past Event",
            summary="Past",
            description="Past",
            category=Event.Category.TALK,
            venue="Old Hall",
            start_at=now - timedelta(days=2),
            end_at=now - timedelta(days=2, hours=-2),
            capacity=20,
            organizer=self.organizer,
            is_published=True,
        )

        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        featured_titles = [event.title for event in response.context["featured_events"]]
        self.assertEqual(
            featured_titles,
            ["Soonest Event", "AI Bootcamp", "Third Event", "Fourth Event"],
        )

    def test_mini_calendar_api_returns_requested_month(self):
        target_start = timezone.now() + timedelta(days=40)
        target_end = target_start + timedelta(hours=2)
        target_event = Event.objects.create(
            title="Target Month Event",
            summary="Target month",
            description="Target month",
            category=Event.Category.WORKSHOP,
            venue="Lab C",
            start_at=target_start,
            end_at=target_end,
            capacity=30,
            organizer=self.organizer,
            is_published=True,
        )
        RSVP.objects.create(event=target_event, user=self.student, status=RSVP.Status.REGISTERED)

        self.client.login(username="student1", password="StrongPass123!")
        response = self.client.get(
            reverse("mini_calendar_api"),
            {"year": target_start.year, "month": target_start.month},
        )
        self.assertEqual(response.status_code, 200)

        payload = response.json()
        self.assertEqual(payload["year"], target_start.year)
        self.assertEqual(payload["month"], target_start.month)

        iso_day = timezone.localtime(target_start).date().isoformat()
        self.assertIn(iso_day, payload["events_by_date"])
        self.assertEqual(payload["events_by_date"][iso_day][0]["title"], "Target Month Event")

    def test_admin_panel_can_delete_user_from_users_table(self):
        self.client.login(username="admin1", password="StrongPass123!")
        users = User.objects.select_related("profile").order_by("id")
        post_data = {"action": "update_users", f"user_{self.student.id}_delete": "1"}

        for user_obj in users:
            if user_obj.id == self.student.id:
                continue
            post_data[f"user_{user_obj.id}_email"] = user_obj.email
            post_data[f"user_{user_obj.id}_role"] = user_obj.profile.role

        response = self.client.post(reverse("admin_panel"), post_data, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(id=self.student.id).exists())

    def test_admin_panel_cannot_delete_self(self):
        self.client.login(username="admin1", password="StrongPass123!")
        users = User.objects.select_related("profile").order_by("id")
        post_data = {"action": "update_users", f"user_{self.admin_user.id}_delete": "1"}
        for user_obj in users:
            if user_obj.id == self.admin_user.id:
                continue
            post_data[f"user_{user_obj.id}_email"] = user_obj.email
            post_data[f"user_{user_obj.id}_role"] = user_obj.profile.role

        response = self.client.post(reverse("admin_panel"), post_data, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(User.objects.filter(id=self.admin_user.id).exists())

    def test_ai_helper_page_and_sidebar_item_access(self):
        guest_response = self.client.get(reverse("ai_helper_page"))
        self.assertEqual(guest_response.status_code, 200)
        self.assertContains(guest_response, "AI Helper")

        class DummyRequest:
            pass

        guest_request = DummyRequest()
        guest_request.user = AnonymousUser()
        guest_request.path = "/ai-helper/"
        guest_items = get_sidebar_items(guest_request, unread_notifications=0)
        guest_keys = {item["key"] for item in guest_items}
        self.assertIn("ai_helper", guest_keys)

        auth_request = DummyRequest()
        auth_request.user = self.student
        auth_request.path = "/ai-helper/"
        auth_items = get_sidebar_items(auth_request, unread_notifications=0)
        auth_keys = {item["key"] for item in auth_items}
        self.assertIn("ai_helper", auth_keys)

    def test_ai_helper_api_predicts_from_typo_text(self):
        response = self.client.post(
            reverse("ai_helper_respond_api"),
            data='{"message":"orgnizer poratl"}',
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("reply", payload)
        self.assertTrue(payload["options"])

    def test_ai_helper_api_intent_route_for_authenticated_user(self):
        self.client.login(username="org1", password="StrongPass123!")
        response = self.client.post(
            reverse("ai_helper_respond_api"),
            data='{"intent_id":"organizer_portal"}',
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        first_option = payload["options"][0]
        self.assertEqual(first_option["type"], "navigate")
        self.assertIn("/organizer-portal/", first_option["url"])

    def test_ai_helper_api_scenario_returns_question_buttons(self):
        self.client.login(username="student1", password="StrongPass123!")
        response = self.client.post(
            reverse("ai_helper_respond_api"),
            data='{"scenario_id":"events_rsvp"}',
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        faq_buttons = [option for option in payload["options"] if option.get("type") == "faq"]
        self.assertTrue(faq_buttons)

    def test_ai_helper_api_faq_returns_answer_and_followups(self):
        self.client.login(username="student1", password="StrongPass123!")
        response = self.client.post(
            reverse("ai_helper_respond_api"),
            data='{"faq_id":"rsvp_what"}',
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("RSVP", payload["reply"])
        self.assertTrue(payload["options"])

    @override_settings(CHAT_MESSAGE_MAX_PER_PAIR=3, CHAT_MESSAGE_RETENTION_DAYS=365)
    def test_chat_send_api_prunes_pair_to_configured_limit(self):
        Friendship.add_friendship(self.student, self.organizer)
        self.client.login(username="student1", password="StrongPass123!")

        for idx in range(6):
            sender = self.student if idx % 2 == 0 else self.organizer
            recipient = self.organizer if idx % 2 == 0 else self.student
            DirectMessage.objects.create(sender=sender, recipient=recipient, body=f"Old message {idx}")

        response = self.client.post(
            reverse("chat_send_api", kwargs={"username": "org1"}),
            data='{"body":"Newest message"}',
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)

        pair_count = DirectMessage.objects.filter(
            (Q(sender=self.student, recipient=self.organizer) | Q(sender=self.organizer, recipient=self.student))
        ).count()
        self.assertEqual(pair_count, 3)

    @override_settings(READ_NOTIFICATION_RETENTION_DAYS=1)
    def test_notifications_view_prunes_old_read_notifications(self):
        self.client.login(username="student1", password="StrongPass123!")
        old_read = Notification.objects.create(user=self.student, message="old read", is_read=True)
        old_unread = Notification.objects.create(user=self.student, message="old unread", is_read=False)
        recent_read = Notification.objects.create(user=self.student, message="recent read", is_read=True)

        old_ts = timezone.now() - timedelta(days=5)
        Notification.objects.filter(id__in=[old_read.id, old_unread.id]).update(created_at=old_ts)

        response = self.client.get(reverse("notifications"))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Notification.objects.filter(id=old_read.id).exists())
        self.assertTrue(Notification.objects.filter(id=old_unread.id).exists())
        self.assertTrue(Notification.objects.filter(id=recent_read.id).exists())

    def test_cleanup_command_removes_old_read_notifications(self):
        old_read = Notification.objects.create(user=self.student, message="to cleanup", is_read=True)
        Notification.objects.filter(id=old_read.id).update(created_at=timezone.now() - timedelta(days=100))
        call_command("cleanup_app_data", chat_days=365, chat_max_per_pair=500, notification_days=30, friend_request_days=90)
        self.assertFalse(Notification.objects.filter(id=old_read.id).exists())
