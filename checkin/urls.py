from django.urls import path
from .views import (
    join_event_direct,
    cancel_event_registration,
    self_checkin_gps,
    event_ticket,
    event_certificate,
    my_tickets,
    checkin_view,
    AddEventMemberCreateView,
    JoinEventListView,
    RemoveEventMemberDeleteView,
    EventUserWishListView,
    AddEventUserWishListCreateView,
    RemoveEventUserWishDeleteView,
    toggle_event_wishlist,
    AbsenseUserList,
    CompleteEventUserList,
)

urlpatterns = [
    path('join/<int:pk>/', join_event_direct, name='join-event'),
    path('ticket/<int:pk>/', event_ticket, name='event-ticket'),
    path('ticket/<int:pk>/cancel/', cancel_event_registration, name='cancel-event-registration'),
    path('ticket/<int:pk>/self-checkin-gps/', self_checkin_gps, name='self-checkin-gps'),
    path('certificate/<int:pk>/', event_certificate, name='event-certificate'),
    path('my-tickets/', my_tickets, name='my-tickets'),
    path('checkin/', checkin_view, name='event-checkin'),
    path('add-event-member/', AddEventMemberCreateView.as_view(), name='add-event-member'),
    path('join-event-list/', JoinEventListView.as_view(), name='join-event-list'),
    path('event-member/<int:pk>/remove/', RemoveEventMemberDeleteView.as_view(), name='remove-event-member'),
    path('event-wish-list/', EventUserWishListView.as_view(), name='event-wish-list'),
    path('add-event-wish-user/', AddEventUserWishListCreateView.as_view(), name='add-event-wish-user'),
    path('event-user-wish/<int:pk>/remove/', RemoveEventUserWishDeleteView.as_view(), name='remove-event-user-wish'),
    path('wishlist/<int:pk>/toggle/', toggle_event_wishlist, name='toggle-event-wishlist'),
    path('absense-user/', AbsenseUserList.as_view(), name='absense-user'),
    path('complete-event-user/', CompleteEventUserList.as_view(), name='complete-event-user'),
]

