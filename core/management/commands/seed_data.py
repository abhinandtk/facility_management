from datetime import time, timedelta
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import User, UserProfile
from complaints.models import Complaint, ComplaintCategory
from complaints.services import ComplaintService
from core.models import SystemSetting
from properties.models import Apartment, Building, Property, TenantProfile
from sla.services import SLAService
from technicians.models import TechnicianProfile, TechnicianSkill
from workorders.services import WorkOrderService


CATEGORIES = [
    ('Plumbing', 'plumbing', 'bi-droplet', 'HIGH', 1),
    ('Electrical', 'electrical', 'bi-lightning-charge', 'HIGH', 2),
    ('HVAC / Air Conditioning', 'hvac', 'bi-thermometer-snow', 'HIGH', 3),
    ('Carpentry', 'carpentry', 'bi-hammer', 'MEDIUM', 4),
    ('Painting', 'painting', 'bi-brush', 'LOW', 5),
    ('Housekeeping', 'housekeeping', 'bi-stars', 'LOW', 6),
    ('Elevator / Lift', 'elevator', 'bi-arrow-down-up', 'EMERGENCY', 7),
    ('Common Area', 'common-area', 'bi-buildings', 'MEDIUM', 8),
    ('Pest Control', 'pest-control', 'bi-bug', 'MEDIUM', 9),
    ('Other', 'other', 'bi-tools', 'LOW', 10),
]


class Command(BaseCommand):
    help = 'Seed realistic demo data for Property Maintenance & Complaint Management System.'

    @transaction.atomic
    def handle(self, *args, **options):
        SLAService.ensure_default_configs()
        SystemSetting.objects.get_or_create(
            key='AUTO_CLOSE_DAYS',
            defaults={'value': '7', 'description': 'Days before resolved complaints auto-close without tenant response.'},
        )

        # Categories & Skills
        categories = {}
        skills = {}
        for name, slug, icon, prio, order in CATEGORIES:
            cat, _ = ComplaintCategory.objects.get_or_create(
                slug=slug,
                defaults={'name': name, 'icon': icon, 'default_priority': prio, 'sort_order': order},
            )
            categories[slug] = cat
            sk, _ = TechnicianSkill.objects.get_or_create(slug=slug, defaults={'name': name})
            skills[slug] = sk

        # Users
        admin, _ = User.objects.get_or_create(
            username='admin',
            defaults={'first_name': 'System', 'last_name': 'Admin', 'email': 'admin@propkeep.local', 'role': User.Role.ADMIN, 'is_staff': True, 'is_superuser': True},
        )
        admin.set_password('demo1234')
        admin.save()
        UserProfile.objects.get_or_create(user=admin)

        sup1, _ = User.objects.get_or_create(
            username='supervisor1',
            defaults={'first_name': 'Elena', 'last_name': 'Vance', 'email': 'elena.vance@propkeep.local', 'phone': '+1-555-0101', 'role': User.Role.SUPERVISOR},
        )
        sup1.set_password('demo1234')
        sup1.save()
        UserProfile.objects.get_or_create(user=sup1, defaults={'department': 'Facility Operations'})

        # Properties, Buildings, Apartments
        prop1, _ = Property.objects.get_or_create(
            code='OAK-01',
            defaults={'name': 'Oakwood Residences', 'property_type': 'RESIDENTIAL', 'address': '420 Oakwood Ave', 'city': 'Austin', 'state': 'TX', 'postal_code': '78701'},
        )
        prop1.supervisors.add(sup1)

        prop2, _ = Property.objects.get_or_create(
            code='HBR-02',
            defaults={'name': 'Harborview Towers', 'property_type': 'APARTMENT_TOWER', 'address': '88 Harbor Blvd', 'city': 'Austin', 'state': 'TX', 'postal_code': '78702'},
        )
        prop2.supervisors.add(sup1)

        b1, _ = Building.objects.get_or_create(property=prop1, code='BLK-A', defaults={'name': 'Tower A', 'floors': 12})
        b2, _ = Building.objects.get_or_create(property=prop2, code='BLK-B', defaults={'name': 'North Wing', 'floors': 18})

        apt101, _ = Apartment.objects.get_or_create(building=b1, unit_number='A-101', defaults={'floor': 1, 'bedrooms': 2, 'area_sqft': 1150})
        apt102, _ = Apartment.objects.get_or_create(building=b1, unit_number='A-102', defaults={'floor': 1, 'bedrooms': 1, 'area_sqft': 820})
        apt201, _ = Apartment.objects.get_or_create(building=b2, unit_number='B-201', defaults={'floor': 2, 'bedrooms': 3, 'area_sqft': 1480})

        # Tenants
        t1, _ = User.objects.get_or_create(
            username='tenant1',
            defaults={'first_name': 'Marcus', 'last_name': 'Chen', 'email': 'marcus.chen@example.com', 'phone': '+1-555-0201', 'role': User.Role.TENANT},
        )
        t1.set_password('demo1234')
        t1.save()
        UserProfile.objects.get_or_create(user=t1)
        TenantProfile.objects.update_or_create(user=t1, defaults={'apartment': apt101})

        t2, _ = User.objects.get_or_create(
            username='tenant2',
            defaults={'first_name': 'Priya', 'last_name': 'Nair', 'email': 'priya.nair@example.com', 'phone': '+1-555-0202', 'role': User.Role.TENANT},
        )
        t2.set_password('demo1234')
        t2.save()
        UserProfile.objects.get_or_create(user=t2)
        TenantProfile.objects.update_or_create(user=t2, defaults={'apartment': apt102})

        # Technicians
        tech1, _ = User.objects.get_or_create(
            username='tech1',
            defaults={'first_name': 'David', 'last_name': 'Miller', 'email': 'david.miller@propkeep.local', 'phone': '+1-555-0301', 'role': User.Role.TECHNICIAN},
        )
        tech1.set_password('demo1234')
        tech1.save()
        UserProfile.objects.get_or_create(user=tech1)
        tp1, _ = TechnicianProfile.objects.get_or_create(user=tech1, defaults={'employee_id': 'TECH-101', 'max_concurrent_jobs': 5})
        tp1.skills.set([skills['plumbing'], skills['hvac']])
        tp1.assigned_properties.set([prop1, prop2])

        tech2, _ = User.objects.get_or_create(
            username='tech2',
            defaults={'first_name': 'Sofia', 'last_name': 'Reyes', 'email': 'sofia.reyes@propkeep.local', 'phone': '+1-555-0302', 'role': User.Role.TECHNICIAN},
        )
        tech2.set_password('demo1234')
        tech2.save()
        UserProfile.objects.get_or_create(user=tech2)
        tp2, _ = TechnicianProfile.objects.get_or_create(user=tech2, defaults={'employee_id': 'TECH-102', 'max_concurrent_jobs': 4})
        tp2.skills.set([skills['electrical'], skills['elevator']])
        tp2.assigned_properties.set([prop1, prop2])

        # Seed sample complaints if none exist
        if not Complaint.objects.exists():
            today = timezone.localdate()

            # 1. Submitted complaint
            ComplaintService.create_complaint(
                tenant=t1,
                apartment=apt101,
                category=categories['electrical'],
                location_within_apartment='Living Room',
                description='Dimmer switch flickers intermittently and makes a buzzing sound.',
                preferred_visit_date=today + timedelta(days=1),
                preferred_visit_start_time=time(10, 0),
                preferred_visit_end_time=time(12, 0),
            )

            # 2. Assigned & Accepted (scheduled for today)
            c2 = ComplaintService.create_complaint(
                tenant=t1,
                apartment=apt101,
                category=categories['plumbing'],
                location_within_apartment='Master Bathroom',
                description='Water leaking slowly under the vanity sink pipe.',
                preferred_visit_date=today,
                preferred_visit_start_time=time(14, 0),
                preferred_visit_end_time=time(16, 0),
            )
            ComplaintService.review_complaint(c2, sup1, 'APPROVED', 'HIGH', 'Approved for urgent plumbing dispatch.')
            wo2 = WorkOrderService.assign_technician(c2, tech1, sup1, scheduled_date=today, scheduled_time_slot='02:00 PM - 04:00 PM')
            WorkOrderService.respond_to_assignment(wo2, tech1, accept=True)

            # 3. Completed & Verified -> Resolved (awaiting tenant feedback)
            c3 = ComplaintService.create_complaint(
                tenant=t2,
                apartment=apt102,
                category=categories['hvac'],
                location_within_apartment='Bedroom',
                description='AC unit blowing warm air despite thermostat set to 68F.',
                preferred_visit_date=today - timedelta(days=1),
            )
            ComplaintService.review_complaint(c3, sup1, 'APPROVED', 'HIGH', 'Dispatching HVAC specialist.')
            wo3 = WorkOrderService.assign_technician(c3, tech1, sup1, scheduled_date=today - timedelta(days=1), scheduled_time_slot='09:00 AM - 11:00 AM')
            WorkOrderService.respond_to_assignment(wo3, tech1, accept=True)
            WorkOrderService.record_arrival(wo3, tech1)
            WorkOrderService.start_work(wo3, tech1, 'Low refrigerant pressure and clogged filter.')
            WorkOrderService.submit_completion(
                wo3, tech1,
                work_performed='Cleaned evaporator coil, replaced air filter, and topped up refrigerant.',
                repair_description='Tested cooling output; vent temperature dropped to 54F.',
                labor_minutes=65,
                completion_notes='Unit running quietly.',
            )
            WorkOrderService.verify_work(wo3, sup1, approved=True, notes='Verified cooling performance.')

            # 4. Closed with feedback
            c4 = ComplaintService.create_complaint(
                tenant=t1,
                apartment=apt101,
                category=categories['carpentry'],
                location_within_apartment='Front Door',
                description='Door latch sticks and requires force to close.',
            )
            ComplaintService.review_complaint(c4, sup1, 'APPROVED', 'LOW', 'Routine carpentry fix.')
            wo4 = WorkOrderService.assign_technician(c4, tech1, sup1, scheduled_date=today - timedelta(days=2))
            WorkOrderService.respond_to_assignment(wo4, tech1, accept=True)
            WorkOrderService.record_arrival(wo4, tech1)
            WorkOrderService.start_work(wo4, tech1, 'Hinge alignment shifted.')
            WorkOrderService.submit_completion(wo4, tech1, 'Adjusted hinges and strike plate.', 'Door closes smoothly.', 30)
            WorkOrderService.verify_work(wo4, sup1, approved=True, notes='Verified.')
            ComplaintService.confirm_and_close(c4, t1, rating=5, timeliness_rating=5, quality_rating=5, comments='Quick and clean repair!')

        self.stdout.write(self.style.SUCCESS('Demo data seeded successfully.'))
