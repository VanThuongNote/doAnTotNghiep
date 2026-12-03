from django.urls import path
from .views import (
    login_page,
    logut_page,
    register_page,
    forgot_password_page,
    profile_page,
    settings_page,
)

urlpatterns = [
    path('login/', login_page, name='login'),
    path('logout/', logut_page, name='logout'),
    path('register/', register_page, name='register'),
    path('forgot-password/', forgot_password_page, name='forgot-password'),
    path('profile/', profile_page, name='profile'),
    path('settings/', settings_page, name='settings'),
]

