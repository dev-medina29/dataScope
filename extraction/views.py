from io import BytesIO, StringIO

import pandas as pd
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from accueil.models import UsageHistory
from .data import create_dataset, dataframe_from_dataset
from .models import Dataset

MAX_UPLOAD_BYTES = 5 * 1024 * 1024


def _read_uploaded_file(uploaded_file):
    extension = uploaded_file.name.rsplit(".", 1)[-1].lower() if "." in uploaded_file.name else ""
    if extension not in {"csv", "xlsx", "xls"}:
        raise ValueError("Choisissez un fichier CSV ou Excel (.csv, .xlsx ou .xls).")
    if uploaded_file.size > MAX_UPLOAD_BYTES:
        raise ValueError("Le fichier est trop volumineux. La taille maximale est de 5 Mo.")
    if extension == "csv":
        return pd.read_csv(uploaded_file)
    return pd.read_excel(uploaded_file)


@login_required
def index(request):
    erreur = None
    dataframe = None
    output = None
    datasets = Dataset.objects.filter(owner=request.user)
    selected_id = request.GET.get("dataset_id") or request.POST.get("dataset_id")
    dataset = None

    if request.method == "POST" and request.POST.get("action") == "clear":
        return redirect(f"{reverse('extraction:index')}?new=1")

    if selected_id:
        dataset = get_object_or_404(datasets, pk=selected_id)
    elif request.GET.get("new") != "1":
        dataset = datasets.first()

    if request.method == "POST" and "fichier" in request.FILES:
        try:
            dataframe = _read_uploaded_file(request.FILES["fichier"])
            if dataframe.empty or len(dataframe.columns) == 0:
                raise ValueError("Le fichier ne contient aucune ligne ou colonne.")
            if len(dataframe.columns) > 100 or len(dataframe) > 10000:
                raise ValueError("Les jeux sont limités à 10 000 lignes et 100 colonnes.")
            dataset = create_dataset(request.user, request.FILES["fichier"].name, dataframe)
            UsageHistory.objects.create(
                user=request.user,
                tool="extraction",
                details={"action": "import", "dataset": dataset.name, "rows": len(dataframe)},
            )
            return redirect(f"{reverse('extraction:index')}?dataset_id={dataset.pk}")
        except Exception as exc:
            erreur = str(exc) if isinstance(exc, ValueError) else "Le fichier n’a pas pu être lu. Vérifiez son format."

    if dataset is not None:
        dataframe = dataframe_from_dataset(dataset)

    if request.method == "POST" and not request.FILES and dataframe is not None:
        result = dataframe.copy()
        selected = [column for column in request.POST.getlist("columns") if column in result.columns]
        filter_column = request.POST.get("filter_column", "")
        filter_operator = request.POST.get("filter_operator", "contains")
        filter_value = request.POST.get("filter_value", "")
        search_value = request.POST.get("search_value", "").strip()
        try:
            if filter_value and filter_column in result.columns:
                series = result[filter_column]
                if filter_operator == "equals":
                    mask = series.astype(str).str.casefold() == filter_value.casefold()
                elif filter_operator in {"greater", "less"}:
                    target = pd.to_numeric(pd.Series([filter_value]), errors="raise").iloc[0]
                    numeric = pd.to_numeric(series, errors="coerce")
                    mask = numeric > target if filter_operator == "greater" else numeric < target
                else:
                    mask = series.astype(str).str.contains(filter_value, case=False, na=False, regex=False)
                result = result[mask]
            if search_value:
                mask = result.astype(str).apply(lambda column: column.str.contains(search_value, case=False, na=False, regex=False)).any(axis=1)
                result = result[mask]
            if "drop_duplicates" in request.POST:
                result = result.drop_duplicates()
            if 'columns' in request.POST:
                result = result[selected]
            action = request.POST.get("action", "preview")
            UsageHistory.objects.create(
                user=request.user,
                tool="extraction",
                details={"action": action, "dataset": dataset.name, "rows": len(result)},
            )
            if action == "csv":
                stream = StringIO()
                result.to_csv(stream, index=False)
                response = HttpResponse(stream.getvalue(), content_type="text/csv; charset=utf-8")
                response["Content-Disposition"] = 'attachment; filename="datascope_export.csv"'
                return response
            if action == "excel":
                stream = BytesIO()
                result.to_excel(stream, index=False, engine="openpyxl")
                response = HttpResponse(stream.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
                response["Content-Disposition"] = 'attachment; filename="datascope_export.xlsx"'
                return response
            output = result
        except (ValueError, TypeError):
            erreur = "Vérifiez la valeur du filtre. Une comparaison numérique nécessite un nombre."
            output = dataframe

    if dataframe is not None and output is None:
        output = dataframe
    filename = dataset.file_name if dataset is not None else ""
    columns = [str(column) for column in dataframe.columns] if dataframe is not None else []
    output_columns = [str(column) for column in output.columns] if output is not None else []
    preview = output.head(50).fillna("").values.tolist() if output is not None else []
    return render(request, "extraction/index.html", {
        "erreur": erreur, "filename": filename, "columns": columns,
        "datasets": datasets, "dataset_id": str(dataset.pk) if dataset else "",
        "output_columns": output_columns, "preview": preview,
        "row_count": len(output) if output is not None else 0,
        "filter_column": request.POST.get("filter_column", ""),
        "filter_operator": request.POST.get("filter_operator", "contains"),
        "filter_value": request.POST.get("filter_value", ""),
        "search_value": request.POST.get("search_value", ""),
        "drop_duplicates": "drop_duplicates" in request.POST,
        "selected_columns": request.POST.getlist("columns"),
        "has_submitted": request.method == "POST",
    })