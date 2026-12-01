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
            wo, self.tech1, 'Unclogged drain and tested flow'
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

    def test_unassigned_supervisor_can_access_all_properties_and_complaints(self):
        other_supervisor = User.objects.create_user(
            username='sup2', password='pw', role=User.Role.SUPERVISOR
        )
        c = ComplaintService.create_complaint(
            tenant=self.tenant1,
            apartment=self.apt1,
            category=self.category,
            location_within_apartment='Kitchen',
            description='Leaking pipe.',
        )
        client = Client()
        client.force_login(other_supervisor)
        resp = client.get(reverse('complaints:supervisor_detail', args=[c.id]))
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(other_supervisor.notifications.filter(related_complaint=c).exists())

    def test_user_management_excludes_technicians_and_tenants(self):
        client = Client()
        client.force_login(self.supervisor)

        resp = client.get(reverse('properties:user_list'))
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn(self.tech1, resp.context['users'])
        self.assertNotIn(self.tenant1, resp.context['users'])
        role_values = [choice[0] for choice in resp.context['form'].fields['role'].choices]
        self.assertNotIn(User.Role.TECHNICIAN, role_values)
        self.assertNotIn(User.Role.TENANT, role_values)

        for blocked_role, uname in [(User.Role.TECHNICIAN, 'tech_blocked'), (User.Role.TENANT, 'tenant_blocked')]:
            post_resp = client.post(reverse('properties:user_list'), {
                'username': uname,
                'first_name': 'Blocked',
                'last_name': 'User',
                'email': f'{uname}@example.com',
                'phone': '',
                'role': blocked_role,
                'password': 'pw',
                'is_active': 'on',
            })
            self.assertEqual(post_resp.status_code, 200)
            self.assertFalse(User.objects.filter(username=uname).exists())

    def test_tenant_management_lists_and_creates_tenants(self):
        client = Client()
        client.force_login(self.supervisor)

        resp = client.get(reverse('properties:tenant_list'))
        self.assertEqual(resp.status_code, 200)
        self.assertIn(self.tenant1, resp.context['tenants'])
        self.assertNotIn(self.supervisor, resp.context['tenants'])

        post_resp = client.post(reverse('properties:tenant_list'), {
            'username': 'ten3',
            'first_name': 'New',
            'last_name': 'Tenant',
            'email': 'ten3@example.com',
            'phone': '+1-555-0199',
            'password': 'pw',
            'apartment': str(self.apt2.id),
            'is_active': 'on',
        })
        self.assertEqual(post_resp.status_code, 302)
        new_tenant = User.objects.get(username='ten3')
        self.assertEqual(new_tenant.role, User.Role.TENANT)
        self.assertEqual(new_tenant.tenant_profile.apartment, self.apt2)

    def test_technician_edit_and_toggle_active(self):
        client = Client()
        client.force_login(self.supervisor)
        tp = self.tech1.technician_profile

        edit_url = reverse('technicians:edit', args=[tp.id])
        self.assertEqual(client.get(edit_url).status_code, 200)

        resp = client.post(edit_url, {
            'first_name': 'David',
            'last_name': 'Updated',
            'email': 'david.updated@example.com',
            'phone': '+1-555-0100',
            'employee_id': 'T-01-NEW',
            'max_concurrent_jobs': 6,
            'availability_status': TechnicianProfile.AvailabilityStatus.BUSY,
            'is_active': 'on',
        })
        self.assertEqual(resp.status_code, 302)
        self.tech1.refresh_from_db()
        tp.refresh_from_db()
        self.assertEqual(self.tech1.last_name, 'Updated')
        self.assertEqual(tp.employee_id, 'T-01-NEW')
        self.assertEqual(tp.max_concurrent_jobs, 6)
        self.assertEqual(tp.availability_status, TechnicianProfile.AvailabilityStatus.BUSY)

        toggle_url = reverse('technicians:toggle_active', args=[tp.id])
        client.post(toggle_url)
        self.tech1.refresh_from_db()
        self.assertFalse(self.tech1.is_active)

        client.post(toggle_url)
        self.tech1.refresh_from_db()
        self.assertTrue(self.tech1.is_active)

    def test_crud_edit_and_toggle_active_endpoints(self):
        client = Client()
        client.force_login(self.supervisor)

        # Property edit & toggle
        client.post(reverse('properties:property_edit', args=[self.prop.id]), {
            'name': 'Updated Towers',
            'code': 'TST-01',
            'property_type': self.prop.property_type,
            'address': self.prop.address,
            'city': 'Dallas',
            'state': '',
            'postal_code': '',
            'country': 'United States',
            'is_active': 'on',
        })
        self.prop.refresh_from_db()
        self.assertEqual(self.prop.name, 'Updated Towers')
        client.post(reverse('properties:property_toggle_active', args=[self.prop.id]))
        self.prop.refresh_from_db()
        self.assertFalse(self.prop.is_active)
        client.post(reverse('properties:property_toggle_active', args=[self.prop.id]))
        self.prop.refresh_from_db()
        self.assertTrue(self.prop.is_active)

        # Building edit & toggle
        client.post(reverse('properties:building_edit', args=[self.building.id]), {
            'property': str(self.prop.id),
            'name': 'Tower B',
            'code': 'TB',
            'floors': 5,
            'is_active': 'on',
        })
        self.building.refresh_from_db()
        self.assertEqual(self.building.name, 'Tower B')
        client.post(reverse('properties:building_toggle_active', args=[self.building.id]))
        self.building.refresh_from_db()
        self.assertFalse(self.building.is_active)

        # Apartment edit & toggle
        client.post(reverse('properties:apartment_edit', args=[self.apt1.id]), {
            'building': str(self.building.id),
            'unit_number': '101A',
            'floor': 2,
            'bedrooms': 2,
            'area_sqft': 900,
            'occupancy_status': Apartment.OccupancyStatus.OCCUPIED,
            'is_active': 'on',
        })
        self.apt1.refresh_from_db()
        self.assertEqual(self.apt1.unit_number, '101A')
        client.post(reverse('properties:apartment_toggle_active', args=[self.apt1.id]))
        self.apt1.refresh_from_db()
        self.assertFalse(self.apt1.is_active)

        # Tenant edit & toggle
        client.post(reverse('properties:tenant_edit', args=[self.tenant1.id]), {
            'first_name': 'Alice',
            'last_name': 'Tenant',
            'email': 'alice@example.com',
            'phone': '',
            'apartment': str(self.apt2.id),
            'is_active': 'on',
        })
        self.tenant1.refresh_from_db()
        self.assertEqual(self.tenant1.first_name, 'Alice')
        self.assertEqual(self.tenant1.tenant_profile.apartment, self.apt2)
        client.post(reverse('properties:tenant_toggle_active', args=[self.tenant1.id]))
        self.tenant1.refresh_from_db()
        self.assertFalse(self.tenant1.is_active)

        # Category edit & toggle
        client.post(reverse('complaints:category_edit', args=[self.category.id]), {
            'name': 'Plumbing & Pipes',
            'slug': 'plumbing',
            'icon': 'bi-droplet',
            'default_priority': 'HIGH',
            'sort_order': 2,
            'is_active': 'on',
        })
        self.category.refresh_from_db()
        self.assertEqual(self.category.name, 'Plumbing & Pipes')
        client.post(reverse('complaints:category_toggle_active', args=[self.category.id]))
        self.category.refresh_from_db()
        self.assertFalse(self.category.is_active)

    def test_reports_analytics_renders_sla_compliance(self):
        client = Client()
        client.force_login(self.supervisor)
        resp = client.get(reverse('reports:analytics'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, '100.0%')

    def test_supervisor_upcoming_schedule_page(self):
        c = ComplaintService.create_complaint(
            tenant=self.tenant1,
            apartment=self.apt1,
            category=self.category,
            location_within_apartment='Kitchen',
            description='Tap leak.',
        )
        ComplaintService.review_complaint(c, self.supervisor, 'APPROVED', 'MEDIUM', 'Approved')
        wo = WorkOrderService.assign_technician(
            c, self.tech1, self.supervisor, scheduled_date=timezone.localdate()
        )

        client = Client()
        client.force_login(self.supervisor)
        resp = client.get(reverse('workorders:supervisor_upcoming'))
        self.assertEqual(resp.status_code, 200)
        self.assertIn(wo, resp.context['page_obj'])

    def test_technician_workload_limit_blocks_assignment(self):
        tp = self.tech1.technician_profile
        tp.max_concurrent_jobs = 1
        tp.save(update_fields=['max_concurrent_jobs'])

        c1 = ComplaintService.create_complaint(
            tenant=self.tenant1,
            apartment=self.apt1,
            category=self.category,
            location_within_apartment='Kitchen',
            description='First leak.',
        )
        ComplaintService.review_complaint(c1, self.supervisor, 'APPROVED', 'MEDIUM', 'OK')
        WorkOrderService.assign_technician(c1, self.tech1, self.supervisor)

        c2 = ComplaintService.create_complaint(
            tenant=self.tenant2,
            apartment=self.apt2,
            category=self.category,
            location_within_apartment='Bath',
            description='Second leak.',
        )
        ComplaintService.review_complaint(c2, self.supervisor, 'APPROVED', 'MEDIUM', 'OK')

        with self.assertRaises(ValidationError) as ctx:
            WorkOrderService.assign_technician(c2, self.tech1, self.supervisor)
        self.assertIn('maximum concurrent job limit', str(ctx.exception))
        self.assertIsNone(c2.active_work_order)

    def test_preferred_visit_time_populates_start_and_end_time_fields(self):
        from datetime import time

        client = Client()
        client.force_login(self.tenant1)
        resp = client.post(reverse('complaints:tenant_create'), {
            'category': str(self.category.id),
            'location_within_apartment': 'Kitchen',
            'description': 'Faucet leak.',
            'preferred_visit_slot': '10:00 AM - 12:00 PM',
            'access_availability': Complaint.AccessAvailability.TENANT_PRESENT,
        })
        self.assertEqual(resp.status_code, 302)
        c = Complaint.objects.get(description='Faucet leak.')
        self.assertEqual(c.preferred_visit_start_time, time(10, 0))
        self.assertEqual(c.preferred_visit_end_time, time(12, 0))
        self.assertEqual(c.preferred_visit_window, '10:00 AM - 12:00 PM')

    def test_tenant_timeline_work_order_history_is_chronological(self):
        c = ComplaintService.create_complaint(
            tenant=self.tenant1,
            apartment=self.apt1,
            category=self.category,
            location_within_apartment='Bath',
            description='Timeline order check.',
        )
        ComplaintService.review_complaint(c, self.supervisor, 'APPROVED', 'MEDIUM', 'OK')
        wo1 = WorkOrderService.assign_technician(c, self.tech1, self.supervisor)
        wo2 = WorkOrderService.assign_technician(c, self.tech2, self.supervisor)

        client = Client()
        client.force_login(self.tenant1)
        resp = client.get(reverse('complaints:tenant_timeline', args=[c.id]))
        self.assertEqual(resp.status_code, 200)
        wo_numbers = [item[0] for item in resp.context['wo_histories']]
        self.assertEqual(wo_numbers[0], wo1.work_order_number)
        self.assertEqual(wo_numbers[-1], wo2.work_order_number)

    def test_admin_crud_actions_create_audit_logs_and_page_renders(self):
        from core.models import AuditLog

        client = Client()
        client.force_login(self.supervisor)

        client.post(reverse('properties:property_toggle_active', args=[self.prop.id]))
        self.assertTrue(
            AuditLog.objects.filter(
                user=self.supervisor,
                action='PROPERTY_DEACTIVATED',
                entity_type='Property',
                entity_id=str(self.prop.id),
            ).exists()
        )

        resp = client.get(reverse('core:audit_logs'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'PROPERTY_DEACTIVATED')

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
