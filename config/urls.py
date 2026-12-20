from django.urls import include, path

from analyse import views as analyse_views
from accueil.admin_site import custom_admin_site

urlpatterns = [
    path("admin/", custom_admin_site.urls),
    path("comptes/", include("accueil.auth_urls")),
    path("", include("accueil.urls")),
    path("analyse/", include("analyse.urls")),
    path("visualisation/", analyse_views.visualisation, name="visualisation"),
    path("extraction/", include("extraction.urls")),
]