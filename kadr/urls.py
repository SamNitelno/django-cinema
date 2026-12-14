from django.contrib import admin
from django.urls import path

from cinema import views

urlpatterns = [
    path("", views.home, name="home"),
    path("sessions/<int:pk>/", views.seats, name="seats"),
    path("sessions/<int:pk>/sell/", views.sell, name="sell"),
    path("tickets/<int:pk>/", views.receipt, name="receipt"),
    path("tickets/<int:pk>/batch/", views.receipt, {"batch": True}, name="batch_receipt"),
    path("login/", views.staff_login, name="login"),
    path("logout/", views.staff_logout, name="logout"),
    path("admin/", admin.site.urls),
]
