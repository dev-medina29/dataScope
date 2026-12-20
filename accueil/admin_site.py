from django.contrib.admin import AdminSite
from django.db.models import Count
from django.db.models.functions import TruncDate

from .models import UsageHistory


class DataScopeAdminSite(AdminSite):
    site_header = "Administration DataScope"
    site_title = "DataScope"
    index_title = "Tableau de bord"
    index_template = "admin/dashboard.html"

    def index(self, request, extra_context=None):
        response = super().index(request, extra_context=extra_context)
        context = response.context_data
        context["analyses_par_jour"] = list(
            UsageHistory.objects.filter(tool="analysis")
            .annotate(day=TruncDate("created_at"))
            .values("day")
            .annotate(total=Count("id"))
            .order_by("day")
        )
        context["outils_populaires"] = list(
            UsageHistory.objects.values("tool")
            .annotate(total=Count("id"))
            .order_by("-total", "tool")
        )
        tool_labels = dict(UsageHistory.TOOL_CHOICES)
        for item in context["outils_populaires"]:
            item["label"] = tool_labels[item["tool"]]
        return response


custom_admin_site = DataScopeAdminSite(name="admin")
