import base64
from collections import Counter
from io import BytesIO
from math import isfinite
from statistics import mean, median, multimode, pvariance, pstdev

import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render

from accueil.models import UsageHistory
from extraction.data import dataframe_from_dataset
from extraction.models import Dataset

OPTIONS_STATISTIQUES = {
    "moyenne": "Moyenne",
    "mediane": "Médiane",
    "mode": "Mode",
    "maximum": "Maximum",
    "minimum": "Minimum",
    "ecart_type": "Écart-type",
    "variance": "Variance",
    "etendue": "Étendue",
}

TYPES_GRAPHIQUES = {
    "line": "Courbe",
    "scatter": "Nuage de points",
    "subplot": "Quatre graphiques",
    "bar": "Diagramme en barres",
    "histogram": "Histogramme",
}


def _calculer_statistiques(nombres, options):
    calculs = {
        "moyenne": lambda: mean(nombres),
        "mediane": lambda: median(nombres),
        "mode": lambda: multimode(nombres),
        "maximum": lambda: max(nombres),
        "minimum": lambda: min(nombres),
        "ecart_type": lambda: pstdev(nombres),
        "variance": lambda: pvariance(nombres),
        "etendue": lambda: max(nombres) - min(nombres),
    }
    resultats = []
    for option in options:
        if option == "mode" and max(Counter(nombres).values()) == 1:
            resultats.append({
                "nom": OPTIONS_STATISTIQUES[option],
                "message": "Aucun mode n’a été trouvé : toutes les valeurs apparaissent une seule fois.",
            })
            continue
        try:
            resultats.append({
                "nom": OPTIONS_STATISTIQUES[option],
                "valeur": calculs[option](),
                "is_mode": option == "mode",
            })
        except (ArithmeticError, ValueError):
            resultats.append({
                "nom": OPTIONS_STATISTIQUES[option],
                "message": "Ce calcul n’a pas pu être effectué avec les valeurs fournies.",
            })
    return resultats


@login_required
def index(request):
    donnees = ""
    options_choisies = []
    resultats = []
    erreur = None
    datasets = Dataset.objects.filter(owner=request.user)
    dataset_id = request.POST.get("dataset_id") or request.GET.get("dataset_id")
    dataset = get_object_or_404(datasets, pk=dataset_id) if dataset_id else datasets.first()
    dataframe = dataframe_from_dataset(dataset) if dataset is not None else None
    numeric_columns = []
    if dataframe is not None:
        for index, column in enumerate(dataframe.columns):
            raw_values = dataframe.iloc[:, index]
            numeric_values = pd.to_numeric(raw_values, errors="coerce")
            invalid_values = raw_values.notna() & numeric_values.isna()
            if not invalid_values.any() and numeric_values.notna().any():
                numeric_columns.append({"index": index, "name": str(column)})

    source = request.POST.get("source", "manual")
    selected_column = request.POST.get("column", "")

    if request.method == "POST":
        donnees = request.POST.get("donnees", "")
        options_choisies = request.POST.getlist("statistiques")
        if source not in {"manual", "imported"}:
            erreur = "Choisissez une source de données valide."
        elif not options_choisies:
            erreur = "Choisissez au moins un calcul à effectuer."
        elif any(option not in OPTIONS_STATISTIQUES for option in options_choisies):
            erreur = "Un choix de calcul n’est pas valide."
        else:
            try:
                if source == "manual":
                    lignes = [
                        ligne.strip().replace(",", ".")
                        for ligne in donnees.splitlines()
                        if ligne.strip()
                    ]
                    if not lignes:
                        raise ValueError("Saisissez au moins un nombre, un par ligne.")
                    try:
                        nombres = [float(ligne) for ligne in lignes]
                    except ValueError as exc:
                        raise ValueError(
                            "Une valeur n’est pas valide. Saisissez un nombre par ligne (ex. 12,5)."
                        ) from exc
                else:
                    if dataframe is None:
                        raise ValueError("Importez d’abord un fichier dans l’espace Extraction de données.")
                    try:
                        column_index = int(selected_column)
                    except (TypeError, ValueError) as exc:
                        raise ValueError("Sélectionnez une colonne numérique valide.") from exc
                    if not 0 <= column_index < len(dataframe.columns):
                        raise ValueError("Sélectionnez une colonne numérique valide.")
                    raw_values = dataframe.iloc[:, column_index]
                    numeric_values = pd.to_numeric(raw_values, errors="coerce")
                    invalid_values = raw_values.notna() & numeric_values.isna()
                    if invalid_values.any():
                        raise ValueError("La colonne sélectionnée contient des valeurs non numériques.")
                    nombres = numeric_values.dropna().astype(float).tolist()
                    if not nombres:
                        raise ValueError("La colonne sélectionnée ne contient aucune valeur numérique.")
                if not all(isfinite(nombre) for nombre in nombres):
                    erreur = "Les valeurs doivent être des nombres finis."
                else:
                    resultats = _calculer_statistiques(nombres, options_choisies)
                    UsageHistory.objects.create(
                        user=request.user,
                        tool="analysis",
                        details={
                            "source": source,
                            "dataset": dataset.name if source == "imported" and dataset else "",
                            "column": dataframe.columns[int(selected_column)] if source == "imported" else "",
                            "statistics": options_choisies,
                            "results": resultats,
                        },
                    )
            except ValueError as exc:
                erreur = str(exc)

    return render(request, "analyse/index.html", {
        "donnees": donnees,
        "source": source,
        "datasets": datasets,
        "dataset_id": str(dataset.pk) if dataset else "",
        "numeric_columns": numeric_columns,
        "selected_column": selected_column or (
            str(numeric_columns[0]["index"]) if numeric_columns else ""
        ),
        "options_statistiques": OPTIONS_STATISTIQUES,
        "options_choisies": options_choisies,
        "resultats": resultats,
        "erreur": erreur,
    })


def _manual_values(raw_values):
    lines = [line.strip().replace(",", ".") for line in raw_values.splitlines() if line.strip()]
    if not lines:
        raise ValueError("Saisissez au moins une valeur numérique.")
    try:
        values = [float(line) for line in lines]
    except ValueError as exc:
        raise ValueError("Chaque ligne doit contenir un nombre valide.") from exc
    if not all(isfinite(value) for value in values):
        raise ValueError("Les valeurs doivent être des nombres finis.")
    if len(values) > 10000:
        raise ValueError("Un graphique est limité à 10 000 valeurs.")
    return values


def _draw_plot(axis, graph_type, labels, values, x_label):
    if graph_type == "line":
        axis.plot(labels, values, marker="o", color="#5934a8")
        axis.set_title("Courbe")
    elif graph_type == "scatter":
        axis.scatter(labels, values, color="#5934a8", alpha=0.8)
        axis.set_title("Nuage de points")
    elif graph_type == "bar":
        axis.bar(labels, values, color="#7957c9")
        axis.set_title("Diagramme en barres")
        axis.tick_params(axis="x", labelrotation=35)
    elif graph_type == "histogram":
        axis.hist(values, bins="auto", color="#7957c9", edgecolor="white")
        axis.set_title("Histogramme")
        axis.set_xlabel("Valeur")
        axis.set_ylabel("Fréquence")
    if graph_type != "histogram":
        axis.set_xlabel(x_label)
        axis.set_ylabel("Valeur")
    axis.grid(axis="y", alpha=0.2)


def _chart_data_uri(graph_type, labels, values, x_label):
    figure = Figure(figsize=(9, 5), constrained_layout=True)
    if graph_type == "subplot":
        axes = figure.subplots(2, 2).flat
        for axis, kind in zip(axes, ("line", "scatter", "bar", "histogram")):
            _draw_plot(axis, kind, labels, values, x_label)
    else:
        _draw_plot(figure.subplots(), graph_type, labels, values, x_label)

    image = BytesIO()
    FigureCanvasAgg(figure).print_png(image)
    return "data:image/png;base64," + base64.b64encode(image.getvalue()).decode("ascii")


@login_required
def visualisation(request):
    erreur = None
    chart = None
    dataframe = None
    datasets = Dataset.objects.filter(owner=request.user)
    dataset_id = request.POST.get("dataset_id") or request.GET.get("dataset_id")
    dataset = None
    if dataset_id:
        dataset = get_object_or_404(datasets, pk=dataset_id)
    else:
        dataset = datasets.first()
    try:
        if dataset is not None:
            dataframe = dataframe_from_dataset(dataset)
    except (ValueError, TypeError, KeyError):
        erreur = "Le jeu importé ne peut pas être rouvert. Veuillez le réimporter."

    source = request.POST.get(
        "source",
        "imported" if dataset is not None else "manual",
    )
    graph_type = request.POST.get("graph_type", "line")
    labels_text = request.POST.get("labels", "")
    values_text = request.POST.get("values", "")
    x_column = request.POST.get("x_column", "")
    y_column = request.POST.get("y_column", "")

    if request.method == "POST" and erreur is None:
        try:
            if graph_type not in TYPES_GRAPHIQUES:
                raise ValueError("Choisissez un type de graphique valide.")

            if source == "manual":
                values = _manual_values(values_text)
                labels = [line.strip() for line in labels_text.splitlines() if line.strip()]
                if labels and len(labels) != len(values):
                    raise ValueError("Le nombre d’étiquettes doit correspondre au nombre de valeurs.")
                if not labels:
                    labels = list(range(1, len(values) + 1))
                x_label = "Étiquette" if labels_text.strip() else "Observation"
            elif source == "imported":
                if dataframe is None:
                    raise ValueError("Importez d’abord un fichier Excel ou CSV dans Extraction de données.")
                try:
                    y_index = int(y_column)
                except (TypeError, ValueError) as exc:
                    raise ValueError("Sélectionnez une colonne de valeurs valide.") from exc
                if not 0 <= y_index < len(dataframe.columns):
                    raise ValueError("Sélectionnez une colonne de valeurs valide.")
                raw_values = dataframe.iloc[:, y_index]
                numeric_values = pd.to_numeric(raw_values, errors="coerce")
                invalid_values = raw_values.notna() & numeric_values.isna()
                if invalid_values.any():
                    raise ValueError("La colonne de valeurs sélectionnée doit contenir uniquement des nombres.")
                valid_rows = numeric_values.notna()
                values = numeric_values[valid_rows].astype(float).tolist()
                if not values:
                    raise ValueError("La colonne sélectionnée ne contient aucune valeur numérique.")
                if not all(isfinite(value) for value in values):
                    raise ValueError("Les valeurs doivent être des nombres finis.")
                if len(values) > 10000:
                    raise ValueError("Un graphique est limité à 10 000 valeurs.")

                x_label = "Observation"
                if x_column:
                    try:
                        x_index = int(x_column)
                    except (TypeError, ValueError) as exc:
                        raise ValueError("Sélectionnez une colonne d’étiquettes valide.") from exc
                    if not 0 <= x_index < len(dataframe.columns):
                        raise ValueError("Sélectionnez une colonne d’étiquettes valide.")
                    labels = dataframe.iloc[:, x_index][valid_rows].fillna("").astype(str).tolist()
                    x_label = str(dataframe.columns[x_index])
                else:
                    labels = list(range(1, len(values) + 1))
            else:
                raise ValueError("Choisissez une source de données valide.")

            if graph_type != "histogram" and len(labels) != len(values):
                raise ValueError("Les étiquettes et les valeurs doivent avoir le même nombre de lignes.")
            chart = _chart_data_uri(graph_type, labels, values, x_label)
            UsageHistory.objects.create(
                user=request.user,
                tool="visualisation",
                details={
                    "graph_type": graph_type,
                    "source": source,
                    "dataset": dataset.name if source == "imported" and dataset else "",
                },
            )
        except ValueError as exc:
            erreur = str(exc)
        except (TypeError, OverflowError):
            erreur = "Vérifiez les données saisies et les colonnes sélectionnées."

    columns = [
        {"index": index, "name": str(column)}
        for index, column in enumerate(dataframe.columns)
    ] if dataframe is not None else []
    return render(request, "analyse/visualisation.html", {
        "erreur": erreur,
        "chart": chart,
        "source": source,
        "graph_type": graph_type,
        "types_graphiques": TYPES_GRAPHIQUES,
        "labels": labels_text,
        "values": values_text,
        "x_column": x_column,
        "y_column": y_column or ("0" if columns else ""),
        "columns": columns,
        "filename": dataset.file_name if dataset else "",
        "datasets": datasets,
        "dataset_id": str(dataset.pk) if dataset else "",
    })