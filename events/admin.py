from django.contrib import admin
from mapbox_location_field.admin import MapAdmin

from .models import (
    Event,
    EventImage,
    EventAgenda,
    EventJobCategoryLinking,
    EventFeedback,
)

# Tải cấu hình Django Admin từ các phân hệ chức năng riêng biệt
import categories.admin  # noqa: F401
import organizers.admin  # noqa: F401
import checkin.admin  # noqa: F401
import rewards.admin  # noqa: F401
import accounts.admin  # noqa: F401
import notifications.admin  # noqa: F401


@admin.register(Event)
class EventAdmin(MapAdmin):
    list_display = (
        'name', 'category', 'organizer_name', 'venue',
        'start_date', 'start_time', 'end_time',
        'ticket_price', 'maximum_attende', 'status',
    )
    search_fields = ('name', 'venue', 'organizer_name')
    list_filter = ('status', 'category', 'scheduled_status')


@admin.register(EventFeedback)
class EventFeedbackAdmin(admin.ModelAdmin):
    list_display = ('event', 'user', 'rating', 'created_at')
    list_filter = ('rating', 'event')
    search_fields = ('user__username', 'event__name', 'comment')


admin.site.register(EventImage)
admin.site.register(EventAgenda)
admin.site.register(EventJobCategoryLinking)
