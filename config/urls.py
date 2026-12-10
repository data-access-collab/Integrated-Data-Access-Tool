from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views import defaults as default_views
from django.views.generic import TemplateView

from idat.users.views import (
    confirm_email_change_view,
    verification_sent_view,
)

from .api import api

urlpatterns = [
    path("", TemplateView.as_view(template_name="pages/home.html"), name="home"),
    path(
        "about/",
        TemplateView.as_view(template_name="pages/about.html"),
        name="about",
    ),
    # Django Admin, use {% url 'admin:index' %}
    path(settings.ADMIN_URL, admin.site.urls),
    # User management
    path("users/", include("idat.users.urls", namespace="users")),
    # before allauth.urls: replace its views of the same name
    path(
        "accounts/confirm-email/<str:key>/",
        confirm_email_change_view,
        name="account_confirm_email",
    ),
    path(
        "accounts/confirm-email/",
        verification_sent_view,
        name="account_email_verification_sent",
    ),
    path("accounts/", include("allauth.urls")),
    # Django apps
    path("legal/", include("idat.legal.urls", namespace="legal")),
    path("", include("idat.core.urls", namespace="core")),
    path("", include("idat.dsa40_applications.urls", namespace="dsa40_applications")),
    path(
        "applications/",
        include("idat.dsa40_wizard.urls", namespace="dsa40_wizard"),
    ),
    # Media files
    *static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT),
]


# API URLS
urlpatterns += [
    # API base url
    path("api/", api.urls),
]

if settings.DEBUG:
    from idat.core.views.dev_gallery import ComponentGalleryView

    # This allows the error pages to be debugged during development, just visit
    # these url in browser to see how these error pages look like.
    urlpatterns += [
        path(
            "400/",
            default_views.bad_request,
            kwargs={"exception": Exception("Bad Request!")},
        ),
        path(
            "403/",
            default_views.permission_denied,
            kwargs={"exception": Exception("Permission Denied")},
        ),
        path(
            "404/",
            default_views.page_not_found,
            kwargs={"exception": Exception("Page not Found")},
        ),
        path("500/", default_views.server_error),
        # Component gallery: every cotton component in all variants, light and dark.
        path(
            "dev/components/",
            ComponentGalleryView.as_view(),
            name="dev-components",
        ),
    ]
    if "debug_toolbar" in settings.INSTALLED_APPS:
        import debug_toolbar

        urlpatterns = [
            path("__debug__/", include(debug_toolbar.urls)),
            *urlpatterns,
        ]
