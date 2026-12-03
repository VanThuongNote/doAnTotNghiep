from django.urls import path
from .views import (
    organizer_directory_view,
    submit_event_proposal,
    my_event_proposals,
    manage_event_proposals,
)

urlpatterns = [
    path('organizers/', organizer_directory_view, name='organizer-directory'),
    path('proposals/create/', submit_event_proposal, name='submit-event-proposal'),
    path('proposals/my/', my_event_proposals, name='my-event-proposals'),
    path('proposals/manage/', manage_event_proposals, name='manage-event-proposals'),
]

