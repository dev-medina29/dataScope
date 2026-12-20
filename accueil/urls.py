from django.urls import path

from . import views

app_name = "accueil"

urlpatterns = [
    path("", views.index, name="index"),
    path("historique/", views.history, name="history"),
]