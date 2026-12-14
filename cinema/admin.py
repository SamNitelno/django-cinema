from django.contrib import admin
from django.utils import timezone

from .models import Film, Hall, Screening


admin.site.site_header = "Кинотеатр «Кадр»"
admin.site.site_title = "Кадр"
admin.site.index_title = "Управление кинотеатром"


@admin.register(Film)
class FilmAdmin(admin.ModelAdmin):
    list_display = ["title", "genre", "duration", "age"]
    search_fields = ["title", "genre"]


@admin.register(Hall)
class HallAdmin(admin.ModelAdmin):
    list_display = ["name", "rows", "columns"]


@admin.register(Screening)
class ScreeningAdmin(admin.ModelAdmin):
    list_display = ["film", "hall", "starts_at", "ends_at", "price"]
    list_select_related = ["film", "hall"]
    list_filter = ["hall", "starts_at"]
    actions = None

    def has_change_permission(self, request, obj=None):
        return super().has_change_permission(request, obj) and (
            obj is None or (obj.starts_at > timezone.now() and not obj.tickets.exists())
        )

    def has_delete_permission(self, request, obj=None):
        return super().has_delete_permission(request, obj) and (
            obj is None or (obj.starts_at > timezone.now() and not obj.tickets.exists())
        )
