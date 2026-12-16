from __future__ import annotations

from typing import TYPE_CHECKING

from allauth.account.decorators import reauthentication_required
from allauth.account.views import ConfirmEmailView, EmailVerificationSentView
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import redirect_to_login
from django.contrib.messages.views import SuccessMessageMixin
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, DetailView, UpdateView

from idat.users.adapters import VERIFICATION_EMAIL_KEY, is_email_change
from idat.users.forms import AffiliationForm, ProfileForm
from idat.users.models import Affiliation, User

if TYPE_CHECKING:
    from django.db.models import QuerySet
    from django.http import HttpRequest, HttpResponse


class UserDetailView(LoginRequiredMixin, DetailView):
    """The Affiliations and Account tabs of My account."""

    tab = "account"

    def get_object(self, queryset: QuerySet | None = None) -> User:
        assert self.request.user.is_authenticated  # type guard
        return self.request.user

    def get_context_data(self, **kwargs) -> dict:
        return super().get_context_data(tab=self.tab, **kwargs)


user_detail_view = UserDetailView.as_view()
user_affiliations_view = UserDetailView.as_view(tab="affiliations")
user_account_view = UserDetailView.as_view(tab="account")


class UserUpdateView(LoginRequiredMixin, SuccessMessageMixin, UpdateView):
    """The Profile tab of My account."""

    model = User
    form_class = ProfileForm
    template_name = "users/user_detail.html"
    context_object_name = "profile"  # the default "user" would hide the signed-in user
    extra_context = {"tab": "profile"}
    success_message = _("Information successfully updated")

    def get_success_url(self) -> str:
        assert self.request.user.is_authenticated  # type guard
        return self.request.user.get_absolute_url()

    def get_object(self, queryset: QuerySet | None = None) -> User:
        assert self.request.user.is_authenticated  # type guard
        # a copy: an invalid form must not change the name shown in the header
        return User.objects.get(pk=self.request.user.pk)


user_detail_view = UserUpdateView.as_view()


class AffiliationMixin(LoginRequiredMixin):
    """The signed-in user's own affiliations; 404 for anyone else's."""

    model = Affiliation
    form_class = AffiliationForm
    success_url = reverse_lazy("users:affiliations")

    def get_queryset(self) -> QuerySet[Affiliation]:
        return self.request.user.affiliations.all()


class AffiliationCreateView(AffiliationMixin, CreateView):
    def form_valid(self, form: AffiliationForm) -> HttpResponse:
        form.instance.user = self.request.user
        return super().form_valid(form)


affiliation_create_view = AffiliationCreateView.as_view()


class AffiliationUpdateView(AffiliationMixin, UpdateView):
    pass


affiliation_update_view = AffiliationUpdateView.as_view()


@login_required
@require_POST
def affiliation_make_primary_view(request: HttpRequest, pk: int) -> HttpResponse:
    get_object_or_404(request.user.affiliations, pk=pk).make_primary()
    return redirect("users:affiliations")


@login_required
@require_POST
def affiliation_remove_view(request: HttpRequest, pk: int) -> HttpResponse:
    affiliation = get_object_or_404(request.user.affiliations, pk=pk)
    if affiliation.can_be_removed:
        affiliation.delete()
    return redirect("users:affiliations")


class VerificationSentView(EmailVerificationSentView):
    """
    allauth's "Check your inbox" page, plus the address the link went to (stored
    in the session by AccountAdapter when it sends the e-mail).
    """

    def get_context_data(self, **kwargs) -> dict:
        context = super().get_context_data(**kwargs)
        context["email"] = self.request.session.get(VERIFICATION_EMAIL_KEY, "")
        return context


verification_sent_view = VerificationSentView.as_view()


class ConfirmEmailChangeView(ConfirmEmailView):
    """
    allauth's confirm page for verification links, stricter for e-mail changes.

    A link proves only control of the mailbox. For a change (is_email_change:
    ACCOUNT_CHANGE_EMAIL adds the new address next to the current one), the switch
    also needs the account itself:
    - signed in to the account the address belongs to: otherwise sign in first
      (with 2FA) and come back.
    - a recent password or 2FA confirmation (allauth's reauthentication_required,
      ACCOUNT_REAUTHENTICATION_TIMEOUT).
    Activation links (the account's only address) are unchanged: no sign-in needed.
    This is what lets MFA_ALLOW_UNVERIFIED_EMAIL lift allauth.mfa's block.
    """

    def dispatch(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        try:
            confirmation = self.get_object()
        except Http404:
            # expired, invalid or used: allauth's view shows that state
            return super().dispatch(request, *args, **kwargs)
        address = confirmation.email_address
        if not is_email_change(address):
            return super().dispatch(request, *args, **kwargs)

        if request.user.is_authenticated and request.user.pk != address.user_id:
            self.logout()
        if not request.user.is_authenticated:
            messages.info(request, _("Sign in to confirm your new e-mail address."))
            return redirect_to_login(request.get_full_path())
        view = reauthentication_required(super().dispatch)
        return view(request, *args, **kwargs)

    def get_context_data(self, **kwargs) -> dict:
        context = super().get_context_data(**kwargs)
        confirmation = context.get("confirmation")
        context["is_email_change"] = bool(
            confirmation and is_email_change(confirmation.email_address)
        )
        return context


confirm_email_change_view = ConfirmEmailChangeView.as_view()
