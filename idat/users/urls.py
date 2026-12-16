from django.urls import path

from idat.users.views import (
    affiliation_create_view,
    affiliation_make_primary_view,
    affiliation_remove_view,
    affiliation_update_view,
    user_account_view,
    user_affiliations_view,
    user_detail_view,
)

app_name = "users"
urlpatterns = [
    path("my-account/affiliations/", view=user_affiliations_view, name="affiliations"),
    path(
        "my-account/affiliations/add/",
        view=affiliation_create_view,
        name="affiliation_add",
    ),
    path(
        "my-account/affiliations/<int:pk>/edit/",
        view=affiliation_update_view,
        name="affiliation_edit",
    ),
    path(
        "my-account/affiliations/<int:pk>/primary/",
        view=affiliation_make_primary_view,
        name="affiliation_make_primary",
    ),
    path(
        "my-account/affiliations/<int:pk>/remove/",
        view=affiliation_remove_view,
        name="affiliation_remove",
    ),
    path("my-account/account/", view=user_account_view, name="account"),
    path("my-account/", view=user_detail_view, name="detail"),
]
