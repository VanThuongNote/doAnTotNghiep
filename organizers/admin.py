from django.contrib import admin
from .models import EventOrganizer, EventProposal


@admin.register(EventOrganizer)
class EventOrganizerAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'unit_type', 'contact_person', 'phone', 'email', 'status')
    search_fields = ('name', 'code', 'contact_person', 'phone')
    list_filter = ('unit_type', 'status')


@admin.register(EventProposal)
class EventProposalAdmin(admin.ModelAdmin):
    list_display = (
        'event_name', 'organizer_name', 'contact_person', 'venue',
        'start_date', 'start_time', 'end_time', 'expected_attendees',
        'estimated_fee', 'fee_payment_status', 'status',
    )
    list_filter = ('status', 'fee_payment_status', 'unit_type', 'category')
    search_fields = ('event_name', 'organizer_name', 'contact_person', 'venue')

