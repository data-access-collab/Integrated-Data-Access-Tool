from django.urls import path

from . import views

app_name = "dsa40_form_handler"
urlpatterns = [
    path(
        "transform/", view=views.GenerateSubmissionTabView.as_view(), name="transform"
    ),
    path(
        "transform/<int:pk>",
        view=views.GenerateSubmissionView.as_view(),
        name="transform",
    ),
]
