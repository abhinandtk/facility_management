import os
from django import forms
from django.conf import settings
from django.core.exceptions import ValidationError
from complaints.models import Complaint, ComplaintCategory, Feedback


def validate_uploaded_files(files):
    max_bytes = getattr(settings, 'MAX_UPLOAD_SIZE_MB', 10) * 1024 * 1024
    allowed = getattr(settings, 'ALLOWED_IMAGE_EXTENSIONS', ['.jpg', '.jpeg', '.png', '.webp', '.gif'])
    for f in files:
        ext = os.path.splitext(f.name)[1].lower()
        if ext not in allowed:
            raise ValidationError(f'Unsupported file type "{ext}". Allowed: {", ".join(allowed)}')
        if f.size > max_bytes:
            raise ValidationError(f'File "{f.name}" exceeds maximum size of {settings.MAX_UPLOAD_SIZE_MB} MB.')


VISIT_TIME_SLOT_CHOICES = [
    ('', 'Anytime'),
    ('08:00 AM - 10:00 AM', '08:00 AM - 10:00 AM'),
    ('10:00 AM - 12:00 PM', '10:00 AM - 12:00 PM'),
    ('12:00 PM - 02:00 PM', '12:00 PM - 02:00 PM'),
    ('02:00 PM - 05:00 PM', '02:00 PM - 05:00 PM'),
    ('05:00 PM - 08:00 PM', '05:00 PM - 08:00 PM'),
]


class ComplaintCreateForm(forms.ModelForm):
    preferred_visit_slot = forms.ChoiceField(
        choices=VISIT_TIME_SLOT_CHOICES,
        required=False,
        label='Preferred Visit Time',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    class Meta:
        model = Complaint
        fields = [
            'category',
            'location_within_apartment',
            'description',
            'preferred_visit_date',
            'access_availability',
        ]
        widgets = {
            'category': forms.Select(attrs={'class': 'form-select'}),
            'location_within_apartment': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. Master Bathroom, Kitchen Sink, Living Room AC',
            }),
            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
                'placeholder': 'Describe the maintenance issue in detail...',
            }),
            'preferred_visit_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'access_availability': forms.Select(attrs={'class': 'form-select'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['category'].queryset = ComplaintCategory.objects.filter(is_active=True)


class TenantAdditionalInfoForm(forms.Form):
    additional_info = forms.CharField(
        label='Additional Details',
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 3,
            'placeholder': 'Provide the requested information or updates...',
        }),
    )


class TenantFeedbackForm(forms.ModelForm):
    class Meta:
        model = Feedback
        fields = ['rating', 'timeliness_rating', 'quality_rating', 'comments', 'would_recommend']
        widgets = {
            'rating': forms.HiddenInput(),
            'timeliness_rating': forms.Select(
                choices=[(i, f'{i} / 5') for i in range(5, 0, -1)],
                attrs={'class': 'form-select'},
            ),
            'quality_rating': forms.Select(
                choices=[(i, f'{i} / 5') for i in range(5, 0, -1)],
                attrs={'class': 'form-select'},
            ),
            'comments': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Share your experience with the repair service...',
            }),
            'would_recommend': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class TenantReopenForm(forms.Form):
    reason = forms.CharField(
        label='Reason for Reopening',
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 3,
            'placeholder': 'Explain why the issue still persists...',
        }),
    )


class SupervisorReviewForm(forms.Form):
    DECISION_CHOICES = [
        ('APPROVED', 'Approve Complaint'),
        ('INFO_REQUESTED', 'Request Additional Information'),
        ('REJECTED', 'Reject Complaint'),
    ]
    decision = forms.ChoiceField(choices=DECISION_CHOICES, widget=forms.Select(attrs={'class': 'form-select'}))
    priority = forms.ChoiceField(choices=Complaint.Priority.choices, widget=forms.Select(attrs={'class': 'form-select'}))
    remarks = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 3,
            'placeholder': 'Add review notes, rejection reason, or information request...',
        }),
    )


class ComplaintCategoryForm(forms.ModelForm):
    class Meta:
        model = ComplaintCategory
        fields = ['name', 'slug', 'description', 'icon', 'default_priority', 'sort_order', 'is_active']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'slug': forms.TextInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'icon': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'bi-tools'}),
            'default_priority': forms.Select(choices=Complaint.Priority.choices, attrs={'class': 'form-select'}),
            'sort_order': forms.NumberInput(attrs={'class': 'form-control'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }
