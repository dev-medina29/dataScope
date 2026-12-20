from django.contrib import admin
from django.contrib.auth.models import Group, User
from django.contrib.auth.admin import GroupAdmin, UserAdmin

from .admin_site import custom_admin_site
from .models import UsageHistory


@admin.register(UsageHistory, site=custom_admin_site)
class UsageHistoryAdmin(admin.ModelAdmin):
    list_display = ("user", "tool", "created_at")
    list_filter = ("tool", "created_at")
    search_fields = ("user__username", "user__email")
    readonly_fields = ("user", "tool", "details", "created_at")

    def has_add_permission(self, request):
        return False


custom_admin_site.register(User, UserAdmin)
custom_admin_site.register(Group, GroupAdmin)
