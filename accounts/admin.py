from django.contrib import admin
from .models import UserProfile, PasswordResetOTP

admin.site.register(UserProfile)
admin.site.register(PasswordResetOTP)

