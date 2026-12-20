from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import PasswordResetForm, UserCreationForm


def _validate_unique_email(email, user=None):
    users = get_user_model()._default_manager.filter(email__iexact=email)
    if user is not None:
        users = users.exclude(pk=user.pk)
    if users.exists():
        raise forms.ValidationError(
            "Cette adresse e-mail est déjà associée à un compte."
        )


class RegistrationForm(UserCreationForm):
    email = forms.EmailField(
        label="Adresse e-mail",
        max_length=254,
        help_text="Utilisée pour réinitialiser votre mot de passe.",
    )

    class Meta(UserCreationForm.Meta):
        fields = ("username", "email")

    def clean_email(self):
        email = self.cleaned_data["email"]
        _validate_unique_email(email)
        return email


class ProfileEmailForm(forms.Form):
    email = forms.EmailField(
        label="Adresse e-mail",
        max_length=254,
        help_text="Utilisée pour réinitialiser votre mot de passe.",
    )

    def __init__(self, *args, user, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        self.fields["email"].initial = user.email

    def clean_email(self):
        email = self.cleaned_data["email"]
        _validate_unique_email(email, user=self.user)
        return email


class ExplicitPasswordResetForm(PasswordResetForm):
    def clean_email(self):
        email = self.cleaned_data["email"]
        if not next(self.get_users(email), None):
            raise forms.ValidationError(
                "Cette adresse e-mail n’est associée à aucun compte actif."
            )
        return email
