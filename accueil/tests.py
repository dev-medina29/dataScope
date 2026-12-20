from django.test import TestCase
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import override_settings
from django.urls import reverse
from urllib.parse import urlsplit
import re

from .models import UsageHistory


class AccountAndHistoryTests(TestCase):
    def test_homepage_exposes_signup_and_login_links(self):
        response = self.client.get(reverse("accueil:index"))

        self.assertContains(response, reverse("auth:signup"))
        self.assertContains(response, reverse("auth:login"))
        self.assertNotContains(response, reverse("analyse:index"))
        self.assertContains(response, "Préparer et explorer")

    def test_account_pages_do_not_include_password_visibility_button(self):
        response = self.client.get(reverse("auth:signup"))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'aria-label="Afficher le mot de passe"')

    def test_authenticated_navigation_groups_account_actions(self):
        user = get_user_model().objects.create_user(
            username="etudiant",
            password="StrongPass!963",
        )
        self.client.force_login(user)

        response = self.client.get(reverse("analyse:index"))

        self.assertContains(response, reverse("analyse:index"))
        self.assertContains(response, "Mon historique")
        self.assertContains(response, "Déconnexion")
        self.assertContains(response, "etudiant")
        self.assertContains(response, "Mon compte")

    def test_signup_creates_and_logs_in_user(self):
        response = self.client.post(reverse("auth:signup"), {
            "username": "nouveau",
            "email": "nouveau@example.com",
            "password1": "StrongPass!963",
            "password2": "StrongPass!963",
        })

        self.assertRedirects(response, reverse("accueil:index"))
        self.assertTrue(self.client.session.get("_auth_user_id"))
        self.assertEqual(
            get_user_model().objects.get(username="nouveau").email,
            "nouveau@example.com",
        )

    def test_signup_accepts_a_six_digit_password(self):
        response = self.client.post(reverse("auth:signup"), {
            "username": "eleve",
            "email": "eleve@example.com",
            "password1": "123456",
            "password2": "123456",
        })

        self.assertRedirects(response, reverse("accueil:index"))

    def test_logout_uses_post_and_ends_session(self):
        user = get_user_model().objects.create_user(
            username="logout-user",
            password="StrongPass!963",
        )
        self.client.force_login(user)

        response = self.client.post(reverse("auth:logout"))

        self.assertRedirects(response, reverse("accueil:index"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_history_requires_login(self):
        response = self.client.get(reverse("accueil:history"))

        self.assertRedirects(
            response,
            f"{reverse('auth:login')}?next={reverse('accueil:history')}",
        )

    def test_history_only_shows_current_users_entries(self):
        current_user = get_user_model().objects.create_user(
            username="current",
            password="StrongPass!963",
        )
        other_user = get_user_model().objects.create_user(
            username="another",
            password="StrongPass!963",
        )
        self.client.force_login(current_user)
        UsageHistory.objects.create(
            user=other_user,
            tool="analysis",
            details={"marker": "private-to-another-user"},
        )
        UsageHistory.objects.create(
            user=current_user,
            tool="analysis",
            details={"marker": "my-history"},
        )

        response = self.client.get(reverse("accueil:history"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "my-history")
        self.assertNotContains(response, "private-to-another-user")

    def test_password_reset_page_renders(self):
        response = self.client.get(reverse("auth:password_reset"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Réinitialiser le mot de passe")
        login_page = self.client.get(reverse("auth:login"))
        self.assertContains(login_page, "Réinitialiser mon mot de passe")

    def test_password_reset_reports_an_unregistered_email(self):
        response = self.client.post(reverse("auth:password_reset"), {
            "email": "absent@example.com",
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Cette adresse e-mail n’est associée à aucun compte actif.")
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend",
        EMAIL_HOST="",
    )
    def test_password_reset_reports_missing_smtp_configuration(self):
        user = get_user_model().objects.create_user(
            username="mail-user",
            email="mail-user@example.com",
            password="ancien-mot-de-passe",
        )

        response = self.client.post(reverse("auth:password_reset"), {
            "email": user.email,
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "L’envoi de courriels n’est pas configuré.")

    def test_password_reset_email_link_changes_password(self):
        user = get_user_model().objects.create_user(
            username="reset-user",
            email="reset@example.com",
            password="ancien-mot-de-passe",
        )

        response = self.client.post(reverse("auth:password_reset"), {
            "email": user.email,
        })

        self.assertRedirects(response, reverse("auth:password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)
        reset_url = re.search(r"https?://\S+", mail.outbox[0].body).group()
        reset_path = urlsplit(reset_url).path
        response = self.client.get(reset_path, follow=True)
        self.assertEqual(response.status_code, 200)
        response = self.client.post(response.request["PATH_INFO"], {
            "new_password1": "123456",
            "new_password2": "123456",
        }, follow=True)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.request["PATH_INFO"], reverse("auth:password_reset_complete"))
        user.refresh_from_db()
        self.assertTrue(user.check_password("123456"))

    def test_profile_can_add_email_for_an_existing_account(self):
        user = get_user_model().objects.create_user(
            username="sans-email",
            password="StrongPass!963",
        )
        self.client.force_login(user)

        response = self.client.post(reverse("auth:profile"), {
            "email": "ajout@example.com",
        })

        self.assertRedirects(response, reverse("auth:profile"))
        user.refresh_from_db()
        self.assertEqual(user.email, "ajout@example.com")
        response = self.client.post(reverse("auth:password_reset"), {
            "email": user.email,
        })
        self.assertRedirects(response, reverse("auth:password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)

    def test_admin_dashboard_aggregates_daily_usage_and_tools(self):
        admin_user = get_user_model().objects.create_superuser(
            username="admin",
            email="admin@example.com",
            password="StrongPass!963",
        )
        UsageHistory.objects.create(user=admin_user, tool="analysis", details={"statistics": ["moyenne"]})
        UsageHistory.objects.create(user=admin_user, tool="visualisation", details={"graph_type": "bar"})
        self.client.force_login(admin_user)

        response = self.client.get(reverse("admin:index"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Analyses par jour")
        self.assertContains(response, "Outils les plus utilisés")
        self.assertContains(response, "Analyse statistique")
