from allauth.account.forms import (
    AddEmailForm,
    ChangePasswordForm,
    LoginForm,
    ReauthenticateForm,
    ResetPasswordForm,
    ResetPasswordKeyForm,
    SignupForm,
)
from allauth.mfa.base.forms import AuthenticateForm
from allauth.mfa.base.forms import ReauthenticateForm as MFAReauthenticateForm
from django import forms
from django.contrib.auth import forms as admin_forms
from django.contrib.auth.password_validation import (
    MinimumLengthValidator,
    get_default_password_validators,
)
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext

from idat.legal.models import LegalDocumentVersion
from idat.legal.services import current_terms
from idat.users.models import Affiliation, User
from idat.users.validators import validate_orcid


class UserAdminChangeForm(admin_forms.UserChangeForm):
    class Meta(admin_forms.UserChangeForm.Meta):
        model = User


class UserAdminCreationForm(admin_forms.AdminUserCreationForm):
    """
    Form for User Creation in the Admin Area.
    To change user signup, see UserSignupForm.
    """

    class Meta(admin_forms.UserCreationForm.Meta):
        model = User
        fields = ("email",)
        error_messages = {
            "email": {"unique": _("This e-mail address is already registered.")},
        }


def min_password_length() -> int | None:
    """min_length of the MinimumLengthValidator setting, if there is one."""
    for validator in get_default_password_validators():
        if isinstance(validator, MinimumLengthValidator):
            return validator.min_length
    return None


def password_length_help() -> str:
    """'At least n characters.' from the MinimumLengthValidator setting."""
    n = min_password_length()
    if n is None:
        return ""
    return ngettext(
        "At least %(n)d character.",
        "At least %(n)d characters.",
        n,
    ) % {"n": n}


class UserSignupForm(SignupForm):
    """The sign-up form, with the profile fields on top of allauth's.
    allauth's AccountAdapter.save_user stores first_name and last_name;
    IDAT's AccountAdapter adds orcid.
    """

    first_name = forms.CharField(label=_("First name"), max_length=150)
    last_name = forms.CharField(label=_("Last name"), max_length=150)
    orcid = forms.CharField(
        label=_("ORCID iD"),
        max_length=19,
        required=False,
        validators=[validate_orcid],
        help_text=_("Optional · speeds up verification with most platforms."),
    )
    terms = forms.BooleanField(
        label=_(
            "I accept the Terms of Use, thereby acknowledging that I can be "
            "banned if abusive use of the Integrated Data Access Tool is detected."
        ),
    )
    # The terms version the page showed (rendered by hand from `shown_terms`, so it's
    # the current one again after an error); acceptance is recorded for this one.
    terms_version = forms.ModelChoiceField(
        queryset=LegalDocumentVersion.objects.published(),
        widget=forms.HiddenInput,
        required=False,
    )

    field_order = [
        "first_name",
        "last_name",
        "email",
        "orcid",
        "password1",
        "password2",
        "terms",
        "terms_version",
    ]

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.linked_terms = current_terms()
        self.fields["email"].label = _("Institutional e-mail")
        self.fields["email"].help_text = _(
            "Platforms use this to verify your affiliation.",
        )
        self.fields["password1"].help_text = password_length_help()

    def clean_orcid(self) -> str | None:
        orcid = self.cleaned_data["orcid"] or None
        if orcid and User.objects.filter(orcid=orcid).exists():
            raise forms.ValidationError(_("This ORCID iD is already registered."))
        return orcid

    def clean(self) -> dict:
        """The accepted terms must be the ones in effect: none yet blocks sign-up, and
        a version that changed while the page was open has to be read again."""
        cleaned_data = super().clean()
        if self.linked_terms is None:
            self.add_error(
                "terms",
                _("Sign-up opens once the Terms of Use are published."),
            )
        elif cleaned_data.get("terms") and (
            cleaned_data.get("terms_version") != self.linked_terms
        ):
            self.add_error(
                "terms",
                _("The Terms of Use have changed. Please read them and accept again."),
            )
        return cleaned_data


class UserLoginForm(LoginForm):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.fields["login"].label = _("E-mail")
        # the page has its own "Forgot password?" link; allauth adds one as help text
        self.fields["password"].help_text = ""
        if "remember" in self.fields:
            self.fields["remember"].label = _("Remember me")


class UserAddEmailForm(AddEmailForm):
    """The "change e-mail" form on /accounts/email/ (ACCOUNT_CHANGE_EMAIL)."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.fields["email"].label = _("New e-mail address")
        self.fields["email"].help_text = _(
            "We send a link to the new address. Until you open it, you keep "
            "signing in with the current one.",
        )
        self.fields["email"].widget.attrs.pop("placeholder", None)


class UserResetPasswordForm(ResetPasswordForm):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.fields["email"].label = _("E-mail")
        self.fields["email"].widget.attrs.pop("placeholder", None)


def setup_new_password_fields(form: forms.Form) -> None:
    """
    Labels and help for allauth's new-password pair (password1, password2) on the
    reset and change pages. The minlength attr feeds the page's requirements box
    (c-forms.password-requirements); the browser checks it on submit too.
    """
    password1 = form.fields["password1"]
    password1.label = _("New password")
    password1.help_text = _("%(length)s A passphrase works well.") % {
        "length": password_length_help(),
    }
    if n := min_password_length():
        password1.widget.attrs["minlength"] = n
    form.fields["password2"].label = _("Repeat new password")
    for field in ("password1", "password2"):
        form.fields[field].widget.attrs.pop("placeholder", None)


class UserResetPasswordKeyForm(ResetPasswordKeyForm):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        setup_new_password_fields(self)


class UserChangePasswordForm(ChangePasswordForm):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        oldpassword = self.fields["oldpassword"]
        oldpassword.label = _("Current password")
        # the page has its own "Forgot password?" link; allauth adds one as help text
        oldpassword.help_text = ""
        oldpassword.widget.attrs.pop("placeholder", None)
        setup_new_password_fields(self)


class UserReauthenticateForm(ReauthenticateForm):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        # the page has its own "Forgot password?" link; allauth adds one as help text
        self.fields["password"].help_text = ""


class MFACodeFieldMixin(forms.Form):
    """Label and help for the code field of the 2FA sign-in and confirm-access steps."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        code = self.fields["code"]
        code.label = _("Authentication code")
        code.help_text = _(
            "From your authenticator app, or one of your recovery codes."
        )
        code.widget.attrs.pop("placeholder", None)


class UserMFAAuthenticateForm(MFACodeFieldMixin, AuthenticateForm):
    pass


class UserMFAReauthenticateForm(MFACodeFieldMixin, MFAReauthenticateForm):
    pass


class ProfileForm(forms.ModelForm):
    """The Profile tab of My account. The sign-in e-mail isn't here: allauth changes it
    (Account tab)."""

    class Meta:
        model = User
        fields = ["first_name", "last_name", "orcid", "personal_email", "location"]
        labels = {
            "first_name": _("First name"),
            "last_name": _("Last name"),
            "personal_email": _("Personal e-mail"),
            "location": _("Location"),
        }
        help_texts = {
            "orcid": _("Optional · speeds up verification with most platforms."),
        }


class AffiliationForm(forms.ModelForm):
    class Meta:
        model = Affiliation
        fields = ["organisation", "role", "location"]
        labels = {
            "organisation": _("Organisation"),
            "role": _("Role in the organisation"),
            "location": _("Location"),
        }
