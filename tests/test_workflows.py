from django.core.exceptions import PermissionDenied, ValidationError
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from complaints.models import Complaint, ComplaintCategory
from complaints.services import ComplaintService
from properties.models import Apartment, Building, Property, TenantProfile
from sla.services import SLAService
from technicians.models import TechnicianProfile
from workorders.models import WorkOrder
from workorders.services import WorkOrderService


class WorkflowAndSecurityTests(TestCase):
    def setUp(self):
        SLAService.ensure_default_configs()
        self.category = ComplaintCategory.objects.create(
            name='Plumbing', slug='plumbing', default_priority='HIGH'
        )
        self.prop = Property.objects.create(
            name='Test Towers', code='TST-01', address='100 Main St', city='Austin'
        )
        self.building = Building.objects.create(property=self.prop, name='Tower A', code='TA')
        self.apt1 = Apartment.objects.create(building=self.building, unit_number='101', floor=1)
        self.apt2 = Apartment.objects.create(building=self.building, unit_number='102', floor=1)

        self.supervisor = User.objects.create_user(
            username='sup', password='pw', role=User.Role.SUPERVISOR
        )
        self.prop.supervisors.add(self.supervisor)

        self.tenant1 = User.objects.create_user(
            username='ten1', password='pw', role=User.Role.TENANT
        )
        TenantProfile.objects.create(user=self.tenant1, apartment=self.apt1)

        self.tenant2 = User.objects.create_user(
            username='ten2', password='pw', role=User.Role.TENANT
        )
        TenantProfile.objects.create(user=self.tenant2, apartment=self.apt2)

        self.tech1 = User.objects.create_user(
            username='tech1', password='pw', role=User.Role.TECHNICIAN
        )
        tp1 = TechnicianProfile.objects.create(user=self.tech1, employee_id='T-01')
        tp1.assigned_properties.add(self.prop)

        self.tech2 = User.objects.create_user(
            username='tech2', password='pw', role=User.Role.TECHNICIAN
        )
        tp2 = TechnicianProfile.objects.create(user=self.tech2, employee_id='T-02')
        tp2.assigned_properties.add(self.prop)

    def test_end_to_end_complaint_workflow(self):
        # 1. Tenant creates complaint
        c = ComplaintService.create_complaint(
            tenant=self.tenant1,
            apartment=self.apt1,
            category=self.category,
            location_within_apartment='Kitchen',
            description='Sink drain is clogged.',
        )
        self.assertTrue(c.complaint_number.startswith('CMP-'))
        self.assertEqual(c.status, Complaint.Status.SUBMITTED)
        self.assertTrue(hasattr(c, 'sla_tracking'))

        # 2. Supervisor reviews & approves
        ComplaintService.review_complaint(c, self.supervisor, 'APPROVED', 'EMERGENCY', 'Urgent leak.')
        c.refresh_from_db()
        self.assertEqual(c.status, Complaint.Status.APPROVED)
        self.assertEqual(c.priority, Complaint.Priority.EMERGENCY)

        # 3. Supervisor assigns technician
        wo = WorkOrderService.assign_technician(c, self.tech1, self.supervisor, scheduled_date=timezone.localdate())
        c.refresh_from_db()
        self.assertEqual(c.status, Complaint.Status.ASSIGNED)
        self.assertEqual(wo.status, WorkOrder.Status.ASSIGNED)

        # 4. Technician accepts
        WorkOrderService.respond_to_assignment(wo, self.tech1, accept=True)
        wo.refresh_from_db()
        self.assertEqual(wo.status, WorkOrder.Status.SCHEDULED)

        # 5. Technician arrives
        WorkOrderService.record_arrival(wo, self.tech1)
        wo.refresh_from_db()
        self.assertEqual(wo.status, WorkOrder.Status.ARRIVED)
        self.assertIsNotNone(wo.arrived_at)

        # 6. Technician starts work & completes
        WorkOrderService.start_work(wo, self.tech1, 'Cleared trap blockage.')
        WorkOrderService.submit_completion(
            wo, self.tech1, 'Unclogged drain', 'Tested flow', 40
        )
        wo.refresh_from_db()
        c.refresh_from_db()
        self.assertEqual(wo.status, WorkOrder.Status.COMPLETED)
        self.assertEqual(c.status, Complaint.Status.PENDING_VERIFICATION)

        # 7. Supervisor verifies
        WorkOrderService.verify_work(wo, self.supervisor, approved=True, notes='Looks good')
        wo.refresh_from_db()
        c.refresh_from_db()
        self.assertEqual(wo.status, WorkOrder.Status.VERIFIED)
        self.assertEqual(c.status, Complaint.Status.RESOLVED)

        # 8. Tenant confirms & closes with rating
        ComplaintService.confirm_and_close(c, self.tenant1, rating=5, comments='Great!')
        c.refresh_from_db()
        wo.refresh_from_db()
        self.assertEqual(c.status, Complaint.Status.CLOSED)
        self.assertEqual(wo.status, WorkOrder.Status.CLOSED)
        self.assertEqual(c.feedback.rating, 5)

    def test_invalid_status_transition_raises(self):
        c = ComplaintService.create_complaint(
            tenant=self.tenant1,
            apartment=self.apt1,
            category=self.category,
            location_within_apartment='Bath',
            description='Tap drips.',
        )
        with self.assertRaises(ValidationError):
            ComplaintService.transition_status(c, Complaint.Status.CLOSED, self.supervisor)

    def test_tenant_apartment_isolation_and_technician_isolation(self):
        c = ComplaintService.create_complaint(
            tenant=self.tenant1,
            apartment=self.apt1,
            category=self.category,
            location_within_apartment='Bath',
            description='Tap drips.',
        )
        ComplaintService.review_complaint(c, self.supervisor, 'APPROVED', 'MEDIUM', 'OK')
        wo = WorkOrderService.assign_technician(c, self.tech1, self.supervisor)

        client = Client()
        # Tenant 2 cannot view Tenant 1's complaint
        client.force_login(self.tenant2)
        resp = client.get(reverse('complaints:tenant_detail', args=[c.id]))
        self.assertEqual(resp.status_code, 403)

        # Tech 2 cannot view Tech 1's work order
        client.force_login(self.tech2)
        resp = client.get(reverse('workorders:technician_detail', args=[wo.id]))
        self.assertEqual(resp.status_code, 403)

    def test_sla_pause_and_resume(self):
        c = ComplaintService.create_complaint(
            tenant=self.tenant1,
            apartment=self.apt1,
            category=self.category,
            location_within_apartment='Hall',
            description='Need info.',
        )
        ComplaintService.review_complaint(c, self.supervisor, 'INFO_REQUESTED', 'MEDIUM', 'Upload photo')
        c.refresh_from_db()
        self.assertEqual(c.status, Complaint.Status.AWAITING_INFORMATION)
        self.assertTrue(c.sla_tracking.is_paused)

        ComplaintService.submit_additional_info(c, self.tenant1, 'Here are the details.')
        c.refresh_from_db()
        c.sla_tracking.refresh_from_db()
        self.assertEqual(c.status, Complaint.Status.UNDER_REVIEW)
        self.assertFalse(c.sla_tracking.is_paused)
