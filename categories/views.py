"""
Views quản lý Danh mục Sự kiện (Thêm, Sửa, Xóa, Danh sách, Tìm kiếm).
"""

from django.views.generic import ListView, CreateView, UpdateView, DeleteView
from django.urls import reverse_lazy
from django.shortcuts import render, redirect
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin

from .models import EventCategory
from .forms import EventCategoryForm


class AdminRequiredMixin(UserPassesTestMixin):
    """Mixin giới hạn quyền truy cập chỉ dành cho Quản trị viên (Staff / Superuser)."""

    def test_func(self):
        return self.request.user.is_authenticated and (
            self.request.user.is_staff or self.request.user.is_superuser
        )

    def handle_no_permission(self):
        messages.error(
            self.request,
            "Chỉ tài khoản Quản trị viên (Admin) mới có quyền thực hiện thao tác này!",
        )
        return redirect('dashboard')


def admin_required(view_func):
    """Decorator kiểm tra quyền Admin cho Function-Based Views."""
    @login_required(login_url='login')
    def _wrapped_view(request, *args, **kwargs):
        if not (request.user.is_staff or request.user.is_superuser):
            messages.error(
                request,
                "Chỉ tài khoản Quản trị viên (Admin) mới có quyền thực hiện thao tác này!",
            )
            return redirect('dashboard')
        return view_func(request, *args, **kwargs)
    return _wrapped_view


class EventCategoryListView(ListView):
    """Cho phép khách vãng lai xem danh mục sự kiện mà không cần đăng nhập."""
    model = EventCategory
    template_name = 'categories/event_category.html'
    context_object_name = 'event_category'
    paginate_by = 12


class EventCategoryCreateView(LoginRequiredMixin, AdminRequiredMixin, CreateView):
    login_url = 'login'
    model = EventCategory
    form_class = EventCategoryForm
    template_name = 'categories/create_event_category.html'

    def form_valid(self, form):
        form.instance.created_user = self.request.user
        form.instance.updated_user = self.request.user
        messages.success(self.request, f"Đã tạo danh mục '{form.instance.name}' thành công!")
        return super().form_valid(form)


class EventCategoryUpdateView(LoginRequiredMixin, AdminRequiredMixin, UpdateView):
    login_url = 'login'
    model = EventCategory
    form_class = EventCategoryForm
    template_name = 'categories/edit_event_category.html'

    def form_valid(self, form):
        form.instance.updated_user = self.request.user
        messages.success(self.request, f"Đã cập nhật danh mục '{form.instance.name}' thành công!")
        return super().form_valid(form)


class EventCategoryDeleteView(LoginRequiredMixin, AdminRequiredMixin, DeleteView):
    login_url = 'login'
    model = EventCategory
    template_name = 'categories/event_category_delete.html'
    success_url = reverse_lazy('event-category-list')


def search_event_category(request):
    data = (request.POST.get('search') or request.GET.get('search') or '').strip()
    if data:
        event_category = EventCategory.objects.filter(name__icontains=data)
        return render(request, 'categories/event_category.html', {'event_category': event_category})
    return redirect('event-category-list')

