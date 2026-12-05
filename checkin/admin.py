from django.contrib import admin
from .models import EventMember, EventUserWishList


@admin.register(EventMember)
class EventMemberAdmin(admin.ModelAdmin):
    list_display = ('user', 'event', 'attend_status', 'payment_status', 'paid_amount', 'status', 'created_date')
    list_editable = ('attend_status', 'payment_status', 'status')
    search_fields = ('user__username', 'user__email', 'event__name')
    list_filter = ('attend_status', 'payment_status', 'status', 'event')
    actions = ['mark_as_attending', 'mark_as_absent', 'mark_as_waiting']

    @admin.action(description='✅ Đánh dấu Đã điểm danh (Attending)')
    def mark_as_attending(self, request, queryset):
        queryset.update(attend_status='attending')

    @admin.action(description='⚠️ Đánh dấu Vắng mặt (Absent)')
    def mark_as_absent(self, request, queryset):
        queryset.update(attend_status='absent')

    @admin.action(description='⏳ Đặt lại Chờ điểm danh (Waiting)')
    def mark_as_waiting(self, request, queryset):
        queryset.update(attend_status='waiting')


admin.site.register(EventUserWishList)

