import pandas as pd
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accueil.models import UsageHistory
from extraction.data import create_dataset


class VisualisationTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="analyste",
            password="StrongPass!963",
        )
        self.client.force_login(self.user)

    def test_manual_input_generates_each_chart_type(self):
        for graph_type in ("line", "scatter", "subplot", "bar", "histogram"):
            with self.subTest(graph_type=graph_type):
                response = self.client.post(reverse("visualisation"), {
                    "source": "manual",
                    "graph_type": graph_type,
                    "labels": "A\nB\nC",
                    "values": "2\n5\n3",
                })

                self.assertEqual(response.status_code, 200)
                self.assertIsNone(response.context["erreur"])
                self.assertTrue(response.context["chart"].startswith("data:image/png;base64,"))

    def test_manual_input_rejects_mismatched_labels(self):
        response = self.client.post(reverse("visualisation"), {
            "source": "manual",
            "graph_type": "line",
            "labels": "A\nB",
            "values": "2\n5\n3",
        })

        self.assertEqual(
            response.context["erreur"],
            "Le nombre d’étiquettes doit correspondre au nombre de valeurs.",
        )
        self.assertIsNone(response.context["chart"])

    def test_imported_dataset_generates_chart(self):
        dataset = create_dataset(self.user, "ventes.csv", pd.DataFrame({
            "Mois": ["Janvier", "Février", "Mars"],
            "Ventes": [2, 5, 3],
        }))

        response = self.client.post(reverse("visualisation"), {
            "source": "imported",
            "graph_type": "bar",
            "x_column": "0",
            "y_column": "1",
            "dataset_id": dataset.pk,
        })

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.context["erreur"])
        self.assertTrue(response.context["chart"].startswith("data:image/png;base64,"))
        self.assertEqual(
            UsageHistory.objects.get(user=self.user).tool,
            "visualisation",
        )

    def test_cannot_visualise_another_users_dataset(self):
        other_user = get_user_model().objects.create_user(
            username="another",
            password="StrongPass!963",
        )
        dataset = create_dataset(other_user, "private.csv", pd.DataFrame({"value": [1]}))

        response = self.client.post(reverse("visualisation"), {
            "source": "imported",
            "dataset_id": dataset.pk,
        })

        self.assertEqual(response.status_code, 404)

    def test_statistics_can_be_calculated_from_an_imported_column(self):
        dataset = create_dataset(self.user, "ventes.csv", pd.DataFrame({
            "Mois": ["Janvier", "Février", "Mars"],
            "Ventes": [2, 5, 3],
        }))

        response = self.client.post(reverse("analyse:index"), {
            "source": "imported",
            "dataset_id": dataset.pk,
            "column": "1",
            "statistiques": ["moyenne", "mediane", "maximum"],
        })

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.context["erreur"])
        self.assertEqual(
            [item["valeur"] for item in response.context["resultats"]],
            [10 / 3, 3, 5],
        )
        history = UsageHistory.objects.get(user=self.user, tool="analysis")
        self.assertEqual(history.details["dataset"], "ventes.csv")
        self.assertEqual(history.details["column"], "Ventes")

    def test_statistics_show_a_message_when_no_mode_exists(self):
        response = self.client.post(reverse("analyse:index"), {
            "source": "manual",
            "donnees": "1\n2\n3",
            "statistiques": ["mode", "moyenne"],
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["resultats"]), 2)
        self.assertIn("Aucun mode n’a été trouvé", response.context["resultats"][0]["message"])
        self.assertEqual(response.context["resultats"][1]["valeur"], 2)

    def test_mode_values_are_rendered_in_the_results(self):
        response = self.client.post(reverse("analyse:index"), {
            "source": "manual",
            "donnees": "1\n2\n2\n3",
            "statistiques": ["mode"],
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["resultats"][0]["valeur"], [2.0])
        self.assertContains(response, "2,00")

    def test_visualisation_requires_login(self):
        self.client.logout()

        response = self.client.get(reverse("visualisation"))

        self.assertRedirects(
            response,
            f"{reverse('auth:login')}?next={reverse('visualisation')}",
        )