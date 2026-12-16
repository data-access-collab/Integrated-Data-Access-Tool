from django.contrib import admin

from idat.vlopse.models import Provider, Vlopse


@admin.register(Provider)
class ProviderAdmin(admin.ModelAdmin):
    list_display = ["name", "slug"]
    search_fields = ["name", "slug"]
    prepopulated_fields = {"slug": ["name"]}


@admin.register(Vlopse)
class VlopseAdmin(admin.ModelAdmin):
    list_display = ["name", "provider", "platform_type", "modality", "active"]
    list_filter = ["active", "platform_type", "modality", "provider"]
    search_fields = ["name", "eu_entity", "provider__name"]
    list_select_related = ["provider"]
