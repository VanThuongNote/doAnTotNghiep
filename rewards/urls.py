from django.urls import path
from .views import CreateUserMark, UserMarkList

urlpatterns = [
    path('create-user-mark/', CreateUserMark.as_view(), name='create-user-mark'),
    path('user-mark/', UserMarkList.as_view(), name='user-mark'),
]

