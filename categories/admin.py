from django.contrib import admin
from .models import EventCategory, JobCategory


@admin.register(EventCategory)
class EventCategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'priority', 'status', 'created_date')
    search_fields = ('name', 'code')
    list_filter = ('status',)


admin.site.register(JobCategory)

