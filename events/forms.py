from django import forms
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .navigation import get_editable_sidebar_items
from .models import Event, UserProfile


class SignUpForm(UserCreationForm):
    email = forms.EmailField(required=True)
    first_name = forms.CharField(max_length=150, required=True)
    last_name = forms.CharField(max_length=150, required=True)
    role = forms.ChoiceField(
        choices=[
            (UserProfile.Role.STUDENT, "Student"),
            (UserProfile.Role.ORGANIZER, "Organizer"),
        ],
        initial=UserProfile.Role.STUDENT,
    )

    class Meta:
        model = User
        fields = ("username", "email", "first_name", "last_name", "role", "password1", "password2")

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"]
        user.first_name = self.cleaned_data["first_name"]
        user.last_name = self.cleaned_data["last_name"]
        if commit:
            user.save()
            profile = user.profile
            profile.role = self.cleaned_data["role"]
            profile.save(update_fields=["role"])
        return user


class LoginForm(AuthenticationForm):
    username = forms.CharField(widget=forms.TextInput(attrs={"autofocus": True}))
    password = forms.CharField(widget=forms.PasswordInput())

    def clean(self):
        username = self.cleaned_data.get("username")
        password = self.cleaned_data.get("password")

        if not username or not password:
            return self.cleaned_data

        user_model = get_user_model()
        username_field = user_model.USERNAME_FIELD
        user = user_model._default_manager.filter(**{f"{username_field}__iexact": username}).first()
        if user is None:
            self.add_error("username", _("No username found."))
            return self.cleaned_data

        self.user_cache = authenticate(
            self.request,
            **{user_model.USERNAME_FIELD: user.get_username(), "password": password},
        )
        if self.user_cache is None:
            self.add_error("password", _("Wrong password."))
            return self.cleaned_data

        self.confirm_login_allowed(self.user_cache)
        return self.cleaned_data


class UserUpdateForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "email")


class ProfileUpdateForm(forms.ModelForm):
    class Meta:
        model = UserProfile
        fields = ("department",)


class SidebarPreferencesForm(forms.Form):
    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.editable_items = get_editable_sidebar_items(user) if user is not None else []
        hidden_keys = set(getattr(getattr(user, "profile", None), "sidebar_hidden_keys", []) or [])

        for item in self.editable_items:
            self.fields[item["key"]] = forms.BooleanField(
                required=False,
                initial=item["key"] not in hidden_keys,
                label=item["label"],
            )

    def save(self):
        if self.user is None:
            return
        hidden = []
        for item in self.editable_items:
            if not self.cleaned_data.get(item["key"], False):
                hidden.append(item["key"])
        profile = self.user.profile
        profile.sidebar_hidden_keys = hidden
        profile.save(update_fields=["sidebar_hidden_keys"])


class AddFriendForm(forms.Form):
    username = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={"placeholder": "Add friend by username"}),
    )
    request_message = forms.CharField(
        max_length=255,
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "Message (optional)"}),
    )


class DirectMessageForm(forms.Form):
    body = forms.CharField(
        max_length=1200,
        widget=forms.Textarea(attrs={"rows": 3, "placeholder": "Type a message..."}),
    )


class EventForm(forms.ModelForm):
    start_at = forms.DateTimeField(
        input_formats=["%Y-%m-%dT%H:%M"],
        widget=forms.DateTimeInput(
            format="%Y-%m-%dT%H:%M",
            attrs={"type": "datetime-local"},
        ),
    )
    end_at = forms.DateTimeField(
        input_formats=["%Y-%m-%dT%H:%M"],
        widget=forms.DateTimeInput(
            format="%Y-%m-%dT%H:%M",
            attrs={"type": "datetime-local"},
        ),
    )

    class Meta:
        model = Event
        fields = [
            "title",
            "summary",
            "description",
            "bring_items",
            "engagement_credits",
            "category",
            "venue",
            "start_at",
            "end_at",
            "capacity",
            "banner_url",
            "tags",
            "is_published",
        ]
        labels = {
            "title": "Event Title",
            "summary": "Do What (Short Intro)",
            "description": "Event Details",
            "bring_items": "Things to Bring",
            "engagement_credits": "Engagement Credits",
            "category": "Event Type",
            "venue": "Where",
            "start_at": "Start Date and Time",
            "end_at": "End Date and Time",
            "capacity": "Capacity",
            "banner_url": "Poster Image URL",
            "tags": "Tags",
            "is_published": "Publish Event Now",
        }
        help_texts = {
            "summary": "One clear line for what participants will do.",
            "description": "Explain flow, highlights and what to prepare.",
            "bring_items": "Example: student ID, laptop, charger, notebook, sportswear.",
            "engagement_credits": "Credits students earn after check-in for this event.",
            "start_at": "Event start.",
            "end_at": "Event end.",
            "banner_url": "Optional: paste a poster image link.",
            "capacity": "Maximum participants.",
        }
        widgets = {
            "summary": forms.Textarea(attrs={"rows": 2}),
            "description": forms.Textarea(attrs={"rows": 6}),
            "bring_items": forms.Textarea(attrs={"rows": 3}),
            "tags": forms.CheckboxSelectMultiple(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["title"].widget.attrs.setdefault("placeholder", "Example: Startup Pitch Night")
        self.fields["summary"].widget.attrs.setdefault(
            "placeholder",
            "Example: Pitch your startup to mentors and investors.",
        )
        self.fields["description"].widget.attrs.setdefault(
            "placeholder",
            "Describe the agenda, who should join and what to bring.",
        )
        self.fields["bring_items"].widget.attrs.setdefault(
            "placeholder",
            "Example: student ID, laptop, charger, notebook.",
        )
        self.fields["engagement_credits"].widget.attrs.setdefault("placeholder", "Example: 10")
        self.fields["venue"].widget.attrs.setdefault("placeholder", "Example: Main Hall")
        self.fields["capacity"].widget.attrs.setdefault("placeholder", "Example: 120")
        self.fields["banner_url"].widget.attrs.setdefault(
            "placeholder",
            "https://example.com/event-poster.jpg",
        )
        if self.instance.pk:
            tz = timezone.get_current_timezone()
            if self.instance.start_at:
                self.initial["start_at"] = self.instance.start_at.astimezone(tz).strftime("%Y-%m-%dT%H:%M")
            if self.instance.end_at:
                self.initial["end_at"] = self.instance.end_at.astimezone(tz).strftime("%Y-%m-%dT%H:%M")


class CheckInForm(forms.Form):
    event = forms.ModelChoiceField(queryset=Event.objects.none())
    code = forms.CharField(max_length=12, min_length=8)

    def __init__(self, *args, **kwargs):
        organizer = kwargs.pop("organizer", None)
        super().__init__(*args, **kwargs)
        if organizer is not None:
            profile = getattr(organizer, "profile", None)
            if organizer.is_superuser or (
                profile and profile.role in {UserProfile.Role.ADMIN, UserProfile.Role.TEST}
            ):
                self.fields["event"].queryset = Event.objects.all()
            else:
                self.fields["event"].queryset = Event.objects.filter(organizer=organizer)
