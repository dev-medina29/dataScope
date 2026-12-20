import json

from django.db import transaction
import pandas as pd

from .models import Dataset, DatasetColumn


def dataframe_from_dataset(dataset):
    stored = dataset.data
    return pd.DataFrame(stored["data"], columns=stored["columns"])


@transaction.atomic
def create_dataset(owner, file_name, dataframe):
    dataframe = dataframe.copy()
    dataframe.columns = [str(column) for column in dataframe.columns]
    contents = json.loads(dataframe.to_json(orient="split", date_format="iso"))
    dataset = Dataset.objects.create(
        owner=owner,
        name=file_name[:255],
        file_name=file_name[:255],
        data=contents,
    )
    DatasetColumn.objects.bulk_create([
        DatasetColumn(dataset=dataset, name=name[:255], position=index)
        for index, name in enumerate(contents["columns"])
    ])
    return dataset
