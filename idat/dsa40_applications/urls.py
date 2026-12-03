from django.urls import path

from idat.dsa40_applications import views

app_name = "dsa40_applications"
urlpatterns = [
    path(
        "project/<int:pk>",
        view=views.ProjectOverview.as_view(),
        name="project_overview",
    ),
    path("case/<int:pk>", view=views.CaseTimeline.as_view(), name="case_overview"),
    path(
        "case/<int:pk>/documents",
        view=views.CaseDocuments.as_view(),
        name="case_documents",
    ),
    path(
        "case/<int:pk>/sharing",
        view=views.CaseSharing.as_view(),
        name="case_sharing",
    ),
    path(
        "case/<int:pk>/sharing/apply",
        view=views.CaseSharingApply.as_view(),
        name="case_sharing_apply",
    ),
    path(
        "case/<int:pk>/reminders",
        view=views.CaseReminders.as_view(),
        name="case_reminders",
    ),
    path(
        "case/<int:pk>/messages/log",
        view=views.CaseLogMessage.as_view(),
        name="case_log_message",
    ),
    path(
        "document/<int:pk>/download",
        view=views.DocumentDownload.as_view(),
        name="document_download",
    ),
]
