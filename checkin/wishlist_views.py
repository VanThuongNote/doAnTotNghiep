"""
Views quản lý Danh sách sự kiện Yêu thích (Wishlist).
"""

from django.views.generic import ListView, CreateView, DeleteView
from django.urls import reverse, reverse_lazy
from django.shortcuts import redirect, get_object_or_404
from django.http import JsonResponse
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin

from .models import EventUserWishList
from .forms import EventUserWishListForm
from categories.views import AdminRequiredMixin


class EventUserWishListView(LoginRequiredMixin, ListView):
    login_url = 'login'
    model = EventUserWishList
    template_name = 'checkin/event_user_wish_list.html'
    context_object_name = 'eventwish'
    paginate_by = 15

    def get_queryset(self):
        qs = EventUserWishList.objects.select_related('event', 'user').order_by('-id')
        if not self.request.user.is_staff and not self.request.user.is_superuser:
            return qs.filter(user=self.request.user)
        return qs


class AddEventUserWishListCreateView(LoginRequiredMixin, AdminRequiredMixin, CreateView):
    login_url = 'login'
    model = EventUserWishList
    form_class = EventUserWishListForm
    template_name = 'checkin/add_event_user_wish.html'

    def form_valid(self, form):
        form.instance.created_user = self.request.user
        form.instance.updated_user = self.request.user
        return super().form_valid(form)


class RemoveEventUserWishDeleteView(LoginRequiredMixin, DeleteView):
    login_url = 'login'
    model = EventUserWishList
    template_name = 'checkin/remove_event_user_wish.html'
    success_url = reverse_lazy('event-wish-list')

    def get_queryset(self):
        if self.request.user.is_staff or self.request.user.is_superuser:
            return EventUserWishList.objects.all()
        return EventUserWishList.objects.filter(user=self.request.user)


@login_required(login_url='login')
def toggle_event_wishlist(request, pk):
    """Thả tim / Bỏ yêu thích sự kiện chỉ với 1 chạm."""
    from events.models import Event
    event = get_object_or_404(Event, pk=pk)
    wish_obj = EventUserWishList.objects.filter(event=event, user=request.user).first()
    if wish_obj:
        wish_obj.delete()
        wished = False
        msg = f"Đã xóa '{event.name}' khỏi danh sách yêu thích."
    else:
        EventUserWishList.objects.create(
            event=event,
            user=request.user,
            status='active',
            created_user=request.user,
            updated_user=request.user,
        )
        wished = True
        msg = f"Đã thêm '{event.name}' vào danh sách sự kiện yêu thích ❤️"

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'status': 'ok', 'wished': wished, 'message': msg})

    messages.success(request, msg)
    next_url = request.META.get('HTTP_REFERER') or reverse('event-detail', args=[event.pk])
    return redirect(next_url)

