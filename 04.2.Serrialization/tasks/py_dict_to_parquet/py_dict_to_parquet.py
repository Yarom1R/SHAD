import pyarrow as pa
import pyarrow.parquet as pq


ValueType = int | list[int] | str | dict[str, str]


def save_rows_to_parquet(rows: list[dict[str, ValueType]], output_filepath: str) -> None:
    """
    Save rows to parquet file.

    :param rows: list of rows containing data.
    :param output_filepath: local filepath for the resulting parquet file.
    :return: None.
    """

    if not rows:
        table = pa.Table.from_batches([], schema=pa.schema([]))
        pq.write_table(table, output_filepath)
        return

    field_order: list[str] = []
    field_types: dict[str, pa.DataType] = {}
    occurrence_count: dict[str, int] = {}

    def get_arrow_type(val: ValueType) -> pa.DataType:
        if isinstance(val, int):
            return pa.int64()
        if isinstance(val, str):
            return pa.string()
        if isinstance(val, list):
            return pa.list_(pa.int64())
        if isinstance(val, dict):
            return pa.map_(pa.string(), pa.string())
        return pa.null()

    for row in rows:
        for key, value in row.items():
            if key not in field_types:
                field_order.append(key)
                field_types[key] = get_arrow_type(value)
            else:
                current_type = get_arrow_type(value)
                if field_types[key] != current_type:
                    raise TypeError(f"Field {key} has different types")

            occurrence_count[key] = occurrence_count.get(key, 0) + 1

    fields = []
    total_rows = len(rows)
    for key in field_order:
        is_nullable = occurrence_count[key] < total_rows
        fields.append(pa.field(key, field_types[key], nullable=is_nullable))

    schema = pa.schema(fields)

    table = pa.Table.from_pylist(rows, schema=schema)

    pq.write_table(table, output_filepath)
