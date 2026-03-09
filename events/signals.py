from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import UserProfile


@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    if created:
        default_role = UserProfile.Role.ADMIN if instance.is_superuser else UserProfile.Role.STUDENT
        UserProfile.objects.create(user=instance, role=default_role)


@receiver(post_save, sender=User)
def save_user_profile(sender, instance, **kwargs):
    profile = getattr(instance, "profile", None)
    if profile:
        profile.save()
