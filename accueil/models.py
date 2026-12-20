from django.conf import settings
from django.db import models


class UsageHistory(models.Model):
    TOOL_CHOICES = [
        ("analysis", "Analyse statistique"),
        ("visualisation", "Visualisation"),
        ("extraction", "Extraction"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="usage_history",
    )
    tool = models.CharField(max_length=32, choices=TOOL_CHOICES)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "historique d’utilisation"
        verbose_name_plural = "historiques d’utilisation"

    def __str__(self):
        return f"{self.get_tool_display()} — {self.user}"
