"""
Điểm tập trung xuất các Views của phân hệ checkin (được chia gọn thành các module con:
helpers, registration_views, ticket_views, qr_views, wishlist_views).
"""

from .helpers import (
    _build_google_calendar_url,
    _promote_next_from_waitlist,
    _resolve_member_from_code,
    _compute_checkin_stats,
)
from .registration_views import (
    join_event_direct,
    cancel_event_registration,
    AddEventMemberCreateView,
    JoinEventListView,
    RemoveEventMemberDeleteView,
)
from .ticket_views import (
    event_ticket,
    ticket_payment_action,
    _apply_member_payment_status,
    event_certificate,
    my_tickets,
)
from .qr_views import (
    self_checkin_gps,
    checkin_view,
    AbsenseUserList,
    CompleteEventUserList,
)
from .wishlist_views import (
    EventUserWishListView,
    AddEventUserWishListCreateView,
    RemoveEventUserWishDeleteView,
    toggle_event_wishlist,
)
