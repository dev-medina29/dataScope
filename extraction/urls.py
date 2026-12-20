from django.urls import path

from . import views

app_name = "extraction"
urlpatterns = [path("", views.index, name="index")]