from django.urls import path

from .views import (
    EventCreateView,
    EventListView,
    EventUpdateView,
    EventDetailView,
    EventDeleteView,
    UpdateEventStatusView,
    CompleteEventList,
    search_event,
    export_event_members_excel,
    export_event_ics,
    submit_event_feedback,
    event_calendar_view,
)

urlpatterns = [
    path('event-create/', EventCreateView.as_view(), name='event-create'),
    path('event-list/', EventListView.as_view(), name='event-list'),
    path('calendar/', event_calendar_view, name='event-calendar'),
    path('event/<int:pk>/edit/', EventUpdateView.as_view(), name='event-edit'),
    path('detail/<int:pk>', EventDetailView.as_view(), name='event-detail'),
    path('delete/<int:pk>', EventDeleteView.as_view(), name='event-delete'),
    path('update-status/<int:pk>/event/', UpdateEventStatusView.as_view(), name='update-event-status'),
    path('complete-event/', CompleteEventList.as_view(), name='complete-event'),
    path('search_event/', search_event, name='search-event'),
    path('export/excel/', export_event_members_excel, name='export-event-members-excel'),
    path('detail/<int:pk>/ics/', export_event_ics, name='export-event-ics'),
    path('detail/<int:pk>/feedback/', submit_event_feedback, name='submit-event-feedback'),
]
