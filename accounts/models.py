import uuid
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Custom user model supporting Tenant, Supervisor, Technician, and Admin roles."""

    class Role(models.TextChoices):
        TENANT = 'TENANT', 'Tenant'
        SUPERVISOR = 'SUPERVISOR', 'Supervisor / Facility Manager'
        TECHNICIAN = 'TECHNICIAN', 'Maintenance Technician'
        ADMIN = 'ADMIN', 'Administrator'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.TENANT,
        db_index=True,
    )
    phone = models.CharField(max_length=30, blank=True)
    avatar = models.FileField(upload_to='avatars/', null=True, blank=True)
    is_verified = models.BooleanField(default=True)

    class Meta:
        ordering = ['first_name', 'last_name', 'username']

    def __str__(self):
        full = self.get_full_name().strip()
        return full if full else self.username

    @property
    def is_tenant(self):
        return self.role == self.Role.TENANT

    @property
    def is_supervisor(self):
        return self.role in (self.Role.SUPERVISOR, self.Role.ADMIN) or self.is_superuser

    @property
    def is_technician(self):
        return self.role == self.Role.TECHNICIAN

    @property
    def initials(self):
        first = (self.first_name or self.username[:1] or 'U')[:1].upper()
        last = (self.last_name or '')[:1].upper()
        return f'{first}{last}' if last else first


class UserProfile(models.Model):
    """Extended profile preferences and contact details."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    department = models.CharField(max_length=100, blank=True)
    address = models.TextField(blank=True)
    emergency_contact = models.CharField(max_length=150, blank=True)
    notification_preferences = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'Profile: {self.user}'
