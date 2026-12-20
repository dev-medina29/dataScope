import logging
import smtplib

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth import views as auth_views
from django.shortcuts import redirect, render

from .forms import ExplicitPasswordResetForm, ProfileEmailForm, RegistrationForm
from .models import UsageHistory

logger = logging.getLogger(__name__)


class PasswordResetView(auth_views.PasswordResetView):
    form_class = ExplicitPasswordResetForm

    def form_valid(self, form):
        smtp_backend = "django.core.mail.backends.smtp.EmailBackend"
        if settings.EMAIL_BACKEND == smtp_backend and not settings.EMAIL_HOST:
            form.add_error(
                None,
                "L’envoi de courriels n’est pas configuré. Contactez l’administrateur.",
            )
            return self.form_invalid(form)

        try:
            return super().form_valid(form)
        except (OSError, smtplib.SMTPException):
            logger.exception("Échec de l’envoi du courriel de réinitialisation")
            form.add_error(
                None,
                "Le courriel n’a pas pu être envoyé. Vérifiez la configuration du serveur de messagerie.",
            )
            return self.form_invalid(form)


def signup(request):
    if request.user.is_authenticated:
        return redirect("accueil:index")
    form = RegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        return redirect("accueil:index")
    return render(request, "registration/signup.html", {"form": form})


@login_required
def profile(request):
    form = ProfileEmailForm(
        request.POST or None,
        user=request.user,
    )
    if request.method == "POST" and form.is_valid():
        request.user.email = form.cleaned_data["email"]
        request.user.save(update_fields=["email"])
        messages.success(request, "Votre adresse e-mail a été mise à jour.")
        return redirect("auth:profile")
    return render(request, "registration/profile.html", {"form": form})


def index(request):
    return render(request, 'accueil/index.html')


@login_required
def history(request):
    entries = UsageHistory.objects.filter(user=request.user)
    return render(request, "accueil/history.html", {"entries": entries})
