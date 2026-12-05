from django.contrib import admin
from django.urls import path, include
from django.contrib.staticfiles.urls import static, staticfiles_urlpatterns

from .views import dashboard
from . import settings

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', dashboard, name='dashboard'),
    path('', include('accounts.urls')),
    path('', include('notifications.urls')),
    path('events/', include('categories.urls')),
    path('events/', include('organizers.urls')),
    path('events/', include('checkin.urls')),
    path('events/', include('rewards.urls')),
    path('events/', include('events.urls')),
    path('ckeditor/', include('ckeditor_uploader.urls')),
]

urlpatterns += staticfiles_urlpatterns()
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
