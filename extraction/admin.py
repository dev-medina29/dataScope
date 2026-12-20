import csv
from io import StringIO

from django.contrib import admin
from django.http import HttpResponse
from django.utils.html import format_html, format_html_join

from accueil.admin_site import custom_admin_site
from .models import Dataset, DatasetColumn


class DatasetColumnInline(admin.TabularInline):
    model = DatasetColumn
    extra = 0


@admin.register(Dataset, site=custom_admin_site)
class DatasetAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "file_name", "created_at", "preview")
    list_filter = ("created_at",)
    search_fields = ("name", "file_name", "owner__username", "owner__email")
    readonly_fields = ("owner", "file_name", "data", "created_at", "updated_at", "preview")
    fields = ("owner", "name", "file_name", "created_at", "updated_at", "data", "preview")
    inlines = (DatasetColumnInline,)
    actions = ("export_selected_csv",)

    @admin.display(description="Aperçu (5 premières lignes)")
    def preview(self, obj):
        if not obj or not obj.data.get("columns"):
            return "Aucune donnée"
        headers = format_html_join("", "<th>{}</th>", ((column,) for column in obj.data["columns"]))
        rows = []
        for row in obj.data.get("data", [])[:5]:
            cells = format_html_join("", "<td>{}</td>", ((value,) for value in row))
            rows.append(format_html("<tr>{}</tr>", cells))
        body = format_html_join("", "{}", ((row,) for row in rows))
        return format_html(
            '<div style="overflow-x:auto"><table><thead><tr>{}</tr></thead><tbody>{}</tbody></table></div>',
            headers,
            body,
        )

    @admin.action(description="Exporter la sélection en CSV")
    def export_selected_csv(self, request, queryset):
        datasets = list(queryset.order_by("pk"))
        column_names = []
        for dataset in datasets:
            for name in dataset.data.get("columns", []):
                if name not in column_names:
                    column_names.append(name)

        stream = StringIO(newline="")
        writer = csv.writer(stream)
        writer.writerow(["jeu_de_donnees", *column_names])
        for dataset in datasets:
            positions = {name: index for index, name in enumerate(dataset.data.get("columns", []))}
            for row in dataset.data.get("data", []):
                writer.writerow([
                    dataset.name,
                    *(row[positions[name]] if name in positions and positions[name] < len(row) else "" for name in column_names),
                ])
        response = HttpResponse(stream.getvalue(), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="jeux_de_donnees.csv"'
        return response