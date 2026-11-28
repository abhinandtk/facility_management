from django.conf import settings
from django.db import models
from core.models import UUIDModel


class Property(UUIDModel):
    """Residential property or community managed by facility supervisors."""

    class PropertyType(models.TextChoices):
        RESIDENTIAL = 'RESIDENTIAL', 'Residential Complex'
        APARTMENT_TOWER = 'APARTMENT_TOWER', 'Apartment Tower'
        VILLA_COMMUNITY = 'VILLA_COMMUNITY', 'Villa Community'
        MIXED_USE = 'MIXED_USE', 'Mixed-Use Development'

    name = models.CharField(max_length=150)
    code = models.CharField(max_length=30, unique=True, db_index=True)
    property_type = models.CharField(
        max_length=30,
        choices=PropertyType.choices,
        default=PropertyType.RESIDENTIAL,
    )
    address = models.TextField()
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100, blank=True)
    postal_code = models.CharField(max_length=20, blank=True)
    country = models.CharField(max_length=100, default='United States')
    supervisors = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name='managed_properties',
        blank=True,
        limit_choices_to={'role__in': ['SUPERVISOR', 'ADMIN']},
    )
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        verbose_name_plural = 'Properties'
        ordering = ['name']

    def __str__(self):
        return f'{self.name} ({self.code})'


class Building(UUIDModel):
    """Building or block within a property."""

    property = models.ForeignKey(Property, on_delete=models.CASCADE, related_name='buildings')
    name = models.CharField(max_length=120)
    code = models.CharField(max_length=30)
    floors = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ['property__name', 'name']
        unique_together = [('property', 'code')]

    def __str__(self):
        return f'{self.property.name} - {self.name}'


class Apartment(UUIDModel):
    """Individual apartment/unit inside a building."""

    class OccupancyStatus(models.TextChoices):
        OCCUPIED = 'OCCUPIED', 'Occupied'
        VACANT = 'VACANT', 'Vacant'
        MAINTENANCE = 'MAINTENANCE', 'Under Maintenance'

    building = models.ForeignKey(Building, on_delete=models.CASCADE, related_name='apartments')
    unit_number = models.CharField(max_length=30)
    floor = models.IntegerField(default=1)
    bedrooms = models.PositiveSmallIntegerField(default=1)
    area_sqft = models.PositiveIntegerField(null=True, blank=True)
    occupancy_status = models.CharField(
        max_length=20,
        choices=OccupancyStatus.choices,
        default=OccupancyStatus.OCCUPIED,
    )
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ['building__name', 'unit_number']
        unique_together = [('building', 'unit_number')]

    def __str__(self):
        return f'{self.building.name} - Unit {self.unit_number}'

    @property
    def property(self):
        return self.building.property


class TenantProfile(UUIDModel):
    """Links a Tenant user to their authorized apartment."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='tenant_profile',
    )
    apartment = models.ForeignKey(
        Apartment,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='tenants',
    )
    lease_start = models.DateField(null=True, blank=True)
    lease_end = models.DateField(null=True, blank=True)
    is_primary_tenant = models.BooleanField(default=True)
    move_in_date = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ['user__first_name', 'user__last_name']

    def __str__(self):
        apt = self.apartment.unit_number if self.apartment else 'Unassigned'
        return f'{self.user} (Unit {apt})'
