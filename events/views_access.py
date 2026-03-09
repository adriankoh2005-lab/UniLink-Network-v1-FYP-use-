from functools import wraps

from django.http import Http404
from django.shortcuts import redirect

from .models import UserProfile

def organizer_required(view_func):
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect("login")
        profile = getattr(request.user, "profile", None)
        if request.user.is_superuser or (
            profile and profile.role in {UserProfile.Role.ORGANIZER, UserProfile.Role.TEST}
        ):
            return view_func(request, *args, **kwargs)
        raise Http404("Organizer access required")

    return _wrapped


def admin_required(view_func):
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect("login")
        profile = getattr(request.user, "profile", None)
        if request.user.is_superuser or (
            profile and profile.role in {UserProfile.Role.ADMIN, UserProfile.Role.TEST}
        ):
            return view_func(request, *args, **kwargs)
        raise Http404("Admin access required")

    return _wrapped


def organizer_or_admin_required(view_func):
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect("login")
        profile = getattr(request.user, "profile", None)
        allowed_roles = {UserProfile.Role.ORGANIZER, UserProfile.Role.ADMIN, UserProfile.Role.TEST}
        if request.user.is_superuser or (profile and profile.role in allowed_roles):
            return view_func(request, *args, **kwargs)
        raise Http404("Organizer/Admin access required")

    return _wrapped


def student_required(view_func):
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect("login")
        profile = getattr(request.user, "profile", None)
        if request.user.is_superuser:
            return view_func(request, *args, **kwargs)
        if profile and profile.role in {UserProfile.Role.STUDENT, UserProfile.Role.TEST}:
            return view_func(request, *args, **kwargs)
        raise Http404("Student access required")

    return _wrapped

