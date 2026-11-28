from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('core.urls')),
    path('accounts/', include('accounts.urls')),
    path('', include('complaints.urls')),
    path('', include('workorders.urls')),
    path('', include('properties.urls')),
    path('', include('technicians.urls')),
    path('', include('sla.urls')),
    path('', include('notifications.urls')),
    path('', include('reports.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
