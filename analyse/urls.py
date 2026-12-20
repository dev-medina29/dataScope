from django.urls import path

from . import views

app_name = "analyse"
urlpatterns = [path("", views.index, name="index")]