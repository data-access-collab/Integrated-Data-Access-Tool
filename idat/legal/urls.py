from django.urls import path

from idat.legal.views import document_view, history_view, version_view

app_name = "legal"
urlpatterns = [
    path("<slug:kind>/", document_view, name="document"),
    path("<slug:kind>/versions/", history_view, name="history"),
    path("<slug:kind>/v/<int:number>/", version_view, name="version"),
]
