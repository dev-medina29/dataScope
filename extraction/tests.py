import pandas as pd
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory
from django.test import TestCase
from django.urls import reverse

from accueil.models import UsageHistory
from accueil.admin_site import custom_admin_site
from .admin import DatasetAdmin
from .data import create_dataset
from .models import Dataset


class DatasetTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="owner",
            password="StrongPass!963",
        )
        self.client.force_login(self.user)

    def test_upload_persists_dataset_and_columns_for_user(self):
        upload = SimpleUploadedFile(
            "ventes.csv",
            b"mois,ventes\nJanvier,12\nFevrier,15\n",
            content_type="text/csv",
        )

        response = self.client.post(reverse("extraction:index"), {"fichier": upload})

        dataset = Dataset.objects.get(owner=self.user)
        self.assertRedirects(
            response,
            f"{reverse('extraction:index')}?dataset_id={dataset.pk}",
        )
        self.assertEqual(list(dataset.columns.values_list("name", flat=True)), ["mois", "ventes"])
        self.assertEqual(dataset.data["data"], [["Janvier", 12], ["Fevrier", 15]])
        self.assertEqual(UsageHistory.objects.get(user=self.user).tool, "extraction")

    def test_dataset_id_is_scoped_to_logged_in_user(self):
        other_user = get_user_model().objects.create_user(
            username="other",
            password="StrongPass!963",
        )
        dataset = create_dataset(other_user, "private.csv", pd.DataFrame({"secret": [1]}))

        response = self.client.get(reverse("extraction:index"), {"dataset_id": dataset.pk})

        self.assertEqual(response.status_code, 404)

    def test_dataset_page_requires_login(self):
        self.client.logout()

        response = self.client.get(reverse("extraction:index"))

        self.assertEqual(response.status_code, 302)

    def test_admin_export_action_exports_selected_datasets_as_csv(self):
        dataset = create_dataset(self.user, "ventes.csv", pd.DataFrame({
            "mois": ["Janvier"],
            "ventes": [12],
        }))
        model_admin = DatasetAdmin(Dataset, custom_admin_site)
        request = RequestFactory().post("/admin/extraction/dataset/")

        response = model_admin.export_selected_csv(
            request,
            Dataset.objects.filter(pk=dataset.pk),
        )

        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn("jeu_de_donnees,mois,ventes", response.content.decode())
        self.assertIn("ventes.csv,Janvier,12", response.content.decode())

    def test_admin_change_page_shows_read_only_dataset_preview(self):
        dataset = create_dataset(self.user, "ventes.csv", pd.DataFrame({
            "mois": ["Janvier"],
            "ventes": [12],
        }))
        admin_user = get_user_model().objects.create_superuser(
            username="admin",
            email="admin@example.com",
            password="StrongPass!963",
        )
        self.client.force_login(admin_user)

        response = self.client.get(
            reverse("admin:extraction_dataset_change", args=[dataset.pk]),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Aperçu (5 premières lignes)")
        self.assertContains(response, "Janvier")