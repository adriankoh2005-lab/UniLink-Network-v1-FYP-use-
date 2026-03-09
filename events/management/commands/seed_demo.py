from datetime import timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.utils import timezone

from events.models import DirectMessage, Event, Friendship, RSVP, Tag, UserProfile


class Command(BaseCommand):
    help = "Seed demo users and events for UniLink Network."

    def create_or_update_user(
        self,
        username,
        password,
        role=UserProfile.Role.STUDENT,
        department="",
        **defaults,
    ):
        user, created = User.objects.get_or_create(username=username, defaults=defaults)
        if created:
            user.set_password(password)
            user.save()
        else:
            changed = False
            for key, value in defaults.items():
                if value and getattr(user, key) != value:
                    setattr(user, key, value)
                    changed = True
            if changed:
                user.save()
            if not user.check_password(password):
                user.set_password(password)
                user.save()
        user.profile.role = role
        user.profile.department = department
        user.profile.save(update_fields=["role", "department"])
        return user

    def handle(self, *args, **options):
        organizer = self.create_or_update_user(
            username="organizer_demo",
            password="Pass12345!",
            role=UserProfile.Role.ORGANIZER,
            department="Student Affairs",
            email="organizer.demo.fyp@gmail.com",
            first_name="Nadia",
            last_name="Rahman",
        )

        student = self.create_or_update_user(
            username="student_demo",
            password="Pass12345!",
            role=UserProfile.Role.STUDENT,
            department="Computer Science",
            email="student.demo.fyp@gmail.com",
            first_name="Aiman",
            last_name="Lee",
        )

        adrian = self.create_or_update_user(
            username="Adrian",
            password="181105",
            role=UserProfile.Role.TEST,
            department="Information Technology",
            email="adriankoh2005@gmail.com",
            first_name="Adrian",
            last_name="Demo",
            is_staff=True,
        )
        adrian_admin = self.create_or_update_user(
            username="Adrian2005",
            password="181105",
            role=UserProfile.Role.ADMIN,
            department="Information Systems",
            email="adrian2005.admin.fyp@gmail.com",
            first_name="Adrian",
            last_name="Admin",
            is_staff=True,
        )
        user_a = self.create_or_update_user(
            username="A",
            password="a123",
            role=UserProfile.Role.ORGANIZER,
            department="Engineering",
            email="a.organizer.fyp@gmail.com",
            first_name="User",
            last_name="A",
        )
        user_b = self.create_or_update_user(
            username="B",
            password="b123",
            role=UserProfile.Role.ORGANIZER,
            department="Business and Entrepreneurship",
            email="b.organizer.fyp@gmail.com",
            first_name="User",
            last_name="B",
        )
        user_c = self.create_or_update_user(
            username="C",
            password="c123",
            role=UserProfile.Role.STUDENT,
            department="Computer Science",
            email="c.student.fyp@gmail.com",
            first_name="User",
            last_name="C",
        )
        user_d = self.create_or_update_user(
            username="D",
            password="d123",
            role=UserProfile.Role.STUDENT,
            department="Design and Multimedia",
            email="d.student.fyp@gmail.com",
            first_name="User",
            last_name="D",
        )

        tag_map = {}
        for tag_name in [
            "AI",
            "Career",
            "Leadership",
            "Startup",
            "Design",
            "DevOps",
            "Python",
            "Django",
            "Research",
            "Sports",
            "Networking",
            "Hackathon",
        ]:
            tag_obj, _ = Tag.objects.get_or_create(name=tag_name)
            tag_map[tag_name] = tag_obj

        now = timezone.now()
        events = [
            {
                "title": "Startup Pitch Night",
                "summary": "Pitch your startup to a panel of mentors.",
                "description": "A campus-wide event for aspiring founders and builders.",
                "category": Event.Category.COMPETITION,
                "venue": "Main Hall",
                "start_at": now + timedelta(days=3),
                "end_at": now + timedelta(days=3, hours=3),
                "capacity": 120,
                "tags": ["Startup", "Leadership", "Networking"],
            },
            {
                "title": "CV & Interview Clinic",
                "summary": "Get your CV reviewed by career advisors.",
                "description": "Hands-on guidance for internship and graduate job applications.",
                "category": Event.Category.WORKSHOP,
                "venue": "Career Center",
                "start_at": now + timedelta(days=7),
                "end_at": now + timedelta(days=7, hours=2),
                "capacity": 60,
                "tags": ["Career", "Leadership", "Networking"],
            },
            {
                "title": "Django Full-Stack Sprint",
                "summary": "Build a mini app in one afternoon.",
                "description": "Rapid workshop to ship a full-stack Django project with auth and CRUD.",
                "category": Event.Category.WORKSHOP,
                "venue": "Computer Lab 2",
                "start_at": now + timedelta(days=10),
                "end_at": now + timedelta(days=10, hours=4),
                "capacity": 70,
                "tags": ["Django", "Python", "Hackathon"],
            },
            {
                "title": "AI Research Lightning Talks",
                "summary": "Students present applied ML projects.",
                "description": "Short technical talks from final-year students and invited mentors.",
                "category": Event.Category.TALK,
                "venue": "Lecture Hall C",
                "start_at": now + timedelta(days=12),
                "end_at": now + timedelta(days=12, hours=2),
                "capacity": 140,
                "tags": ["AI", "Research", "Python"],
            },
            {
                "title": "Campus UI Design Jam",
                "summary": "Collaborative challenge to redesign campus platforms.",
                "description": "Design sprint with mentors and critique rounds.",
                "category": Event.Category.COMPETITION,
                "venue": "Innovation Studio",
                "start_at": now + timedelta(days=15),
                "end_at": now + timedelta(days=15, hours=3),
                "capacity": 80,
                "tags": ["Design", "Startup", "Networking"],
            },
            {
                "title": "DevOps for Student Projects",
                "summary": "Deploy, monitor and maintain your FYP apps.",
                "description": "Practical DevOps session covering CI, logs and release workflows.",
                "category": Event.Category.TALK,
                "venue": "Seminar Room B",
                "start_at": now + timedelta(days=17),
                "end_at": now + timedelta(days=17, hours=2),
                "capacity": 90,
                "tags": ["DevOps", "Django", "Python"],
            },
            {
                "title": "Weekend Sports Carnival",
                "summary": "Friendly matches across multiple sports.",
                "description": "Open registration for basketball, futsal, badminton and relay events.",
                "category": Event.Category.SPORTS,
                "venue": "Sports Complex",
                "start_at": now + timedelta(days=20),
                "end_at": now + timedelta(days=20, hours=5),
                "capacity": 250,
                "tags": ["Sports", "Networking", "Leadership"],
            },
            {
                "title": "Open Source Contribution Day",
                "summary": "Contribute to real-world projects with mentors.",
                "description": "A club event to practice collaboration and version control on OSS issues.",
                "category": Event.Category.CLUB,
                "venue": "Library Co-Working Space",
                "start_at": now + timedelta(days=22),
                "end_at": now + timedelta(days=22, hours=4),
                "capacity": 100,
                "tags": ["Python", "Django", "DevOps"],
            },
        ]

        attendees = [user_c, user_d]

        for payload in events:
            tag_names = payload.pop("tags")
            event, _ = Event.objects.update_or_create(
                title=payload["title"],
                organizer=organizer,
                defaults={**payload, "is_published": True},
            )
            event.tags.set([tag_map[name] for name in tag_names if name in tag_map])
            for attendee in attendees:
                RSVP.objects.get_or_create(
                    event=event,
                    user=attendee,
                    defaults={"status": RSVP.Status.REGISTERED},
                )

        friendship_pairs = [
            (adrian, user_a),
            (adrian, user_b),
            (adrian, user_c),
            (adrian, user_d),
            (adrian_admin, user_a),
            (adrian_admin, user_b),
            (student, user_c),
            (student, user_d),
        ]
        for left_user, right_user in friendship_pairs:
            Friendship.add_friendship(left_user, right_user)

        sample_messages = [
            (adrian, user_a, "Hi A, can you coordinate the next organizer briefing?"),
            (user_a, adrian, "Sure, I will set it up by tonight."),
            (adrian, user_b, "B, please review the event logistics checklist."),
            (user_b, adrian, "Got it. I will send updates after class."),
            (user_c, student, "Are you joining the Django Full-Stack Sprint?"),
            (student, user_c, "Yes, already registered. See you there."),
        ]
        for sender, recipient, body in sample_messages:
            if not DirectMessage.objects.filter(sender=sender, recipient=recipient, body=body).exists():
                DirectMessage.objects.create(sender=sender, recipient=recipient, body=body)

        self.stdout.write(self.style.SUCCESS("Demo data seeded."))
        self.stdout.write("Organizer login: organizer_demo / Pass12345!")
        self.stdout.write("Student login: student_demo / Pass12345!")
        self.stdout.write("Adrian login (Test): Adrian / 181105")
        self.stdout.write("Adrian2005 login (Admin): Adrian2005 / 181105")
        self.stdout.write("A / a123 (Organizer), B / b123 (Organizer), C / c123 (Student), D / d123 (Student)")

