import csv
import json
from django.db.models import Avg, Count
from django.http import HttpResponse
from django.shortcuts import render

from complaints.models import Complaint, Feedback
from core.permissions import get_supervisor_properties, role_required
from sla.models import SLATracking
from technicians.models import TechnicianProfile


@role_required('SUPERVISOR', 'ADMIN')
def analytics(request):
    props = get_supervisor_properties(request.user)
    qs = Complaint.objects.filter(property__in=props)

    by_category = list(qs.values('category__name').annotate(total=Count('id')).order_by('-total'))
    by_status = list(qs.values('status').annotate(total=Count('id')).order_by('-total'))
    by_priority = list(qs.values('priority').annotate(total=Count('id')))
    by_property = list(qs.values('property__name').annotate(total=Count('id')).order_by('-total'))

    sla_qs = SLATracking.objects.filter(complaint__property__in=props)
    sla_total = sla_qs.count()
    sla_breached = sla_qs.filter(is_breached=True).count()
    sla_met = sla_total - sla_breached

    feedback_qs = Feedback.objects.filter(complaint__property__in=props).select_related('complaint', 'tenant', 'technician')
    avg_rating = feedback_qs.aggregate(avg=Avg('rating'))['avg']

    tech_stats = TechnicianProfile.objects.filter(assigned_properties__in=props).distinct().select_related('user')

    return render(request, 'reports/analytics.html', {
        'total_complaints': qs.count(),
        'resolved_count': qs.filter(status__in=['RESOLVED', 'CLOSED']).count(),
        'sla_compliance': round((sla_met / sla_total * 100), 1) if sla_total else 100.0,
        'avg_rating': round(avg_rating, 2) if avg_rating else '—',
        'by_category_json': json.dumps(by_category),
        'by_status_json': json.dumps(by_status),
        'by_priority_json': json.dumps(by_priority),
        'sla_summary_json': json.dumps({'met': sla_met, 'breached': sla_breached}),
        'by_property': by_property,
        'tech_stats': tech_stats,
        'recent_feedback': feedback_qs[:8],
    })


@role_required('SUPERVISOR', 'ADMIN')
def export_csv(request):
    props = get_supervisor_properties(request.user)
    qs = Complaint.objects.filter(property__in=props).select_related(
        'category', 'property', 'building', 'apartment', 'tenant'
    )
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="complaints_report.csv"'
    writer = csv.writer(response)
    writer.writerow(['Complaint #', 'Property', 'Building', 'Apartment', 'Category', 'Priority', 'Status', 'Tenant', 'Created At', 'Resolved At'])
    for c in qs:
        writer.writerow([
            c.complaint_number,
            c.property.name,
            c.building.name,
            c.apartment.unit_number,
            c.category.name,
            c.get_priority_display(),
            c.get_status_display(),
            str(c.tenant),
            c.created_at.strftime('%Y-%m-%d %H:%M'),
            c.resolved_at.strftime('%Y-%m-%d %H:%M') if c.resolved_at else '',
        ])
    return response
