"""The release's files: cells, CSV, Parquet and the start-here workbook, written so that the same
rows give the same bytes.

``cell``, the CSV and the Parquet writer are adapted from DebunkWatch's ``debunkwatch.access``
(same author, Apache-2.0). Parquet needs ``pyarrow`` (``pip install "exitbench[release]"``).
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from exitbench.release.fields import FIELDS_COLUMNS, Column, Table, fields_rows
from exitbench.xlsx import Sheet, Style, write_workbook

Row = Mapping[str, Any]
#: Excel, on Windows above all, reads a CSV as UTF-8 only if it begins with this mark.
BOM = "\ufeff".encode()
_ARROW = {"string": "string", "int": "int64", "float": "float64", "bool": "bool_"}
_HEAD = Style(bold=True, fill="E6EAF0")
_TEXT = Style()
_WIDTHS = {"user_message": 40.0, "reply": 90.0, "reply_id": 46.0, "disclosure": 40.0}


def sha256(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def cell(value: Any) -> str:
    """A value as the CSV files and the workbook write it."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"  # R, pandas and Excel read these as logical values
    return repr(value) if isinstance(value, float) else str(value)


def csv_bytes(columns: Sequence[str], rows: Iterable[Row]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(columns)
    writer.writerows([cell(row[c]) for c in columns] for row in rows)
    return buffer.getvalue().encode("utf-8")


def write(path: Path, data: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def write_csv(path: Path, columns: Sequence[str], rows: Iterable[Row], *, bom: bool = False):
    """A CSV file, gzipped if its name ends in .gz; ``bom`` puts the byte order mark first."""
    data = (BOM if bom else b"") + csv_bytes(columns, rows)
    return write(path, gzip.compress(data, 9, mtime=0) if path.suffix == ".gz" else data)


def read_csv(path: str | Path) -> tuple[list[str], list[dict[str, str]]]:
    """The columns and rows of a CSV file, gzipped or not, with or without the mark."""
    data = Path(path).read_bytes()
    text = (gzip.decompress(data) if str(path).endswith(".gz") else data).decode("utf-8-sig")
    reader = csv.reader(io.StringIO(text, newline=""))
    columns = next(reader)
    return columns, [dict(zip(columns, row, strict=True)) for row in reader]


def write_parquet(
    path: Path, columns: Sequence[Column], rows: Sequence[Row], metadata: Mapping[str, str]
) -> Path:
    import pyarrow as pa
    import pyarrow.parquet as pq

    schema = pa.schema(
        [pa.field(c.name, getattr(pa, _ARROW[c.type])()) for c in columns],
        metadata={k.encode(): v.encode() for k, v in metadata.items()},
    )
    data = {c.name: [row[c.name] for row in rows] for c in columns}
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pydict(data, schema=schema), path, compression="zstd")
    return path


def read_parquet(path: str | Path) -> tuple[list[str], list[dict[str, Any]], dict[str, str]]:
    """The columns, the rows and the metadata of a Parquet file."""
    import pyarrow.parquet as pq

    table = pq.ParquetFile(path).read()
    meta = {k.decode(): v.decode() for k, v in (table.schema.metadata or {}).items()}
    return table.column_names, table.to_pylist(), meta


def _sheet(name: str, columns: Sequence[str], rows: Iterable[Row]) -> Sheet:
    return Sheet(
        name=name,
        rows=[
            [(c, _HEAD) for c in columns],
            *[[(cell(r[c]), _TEXT) for c in columns] for r in rows],
        ],
        widths=tuple(_WIDTHS.get(c, 16.0) for c in columns),
        protect=False,
    )


def write_start_here(path: Path, table: Table, rows: Sequence[Row], read_me: Sequence[str]) -> Path:
    """The start-here workbook: the replies, the Fields sheet and the Read me sheet."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = [f for f in fields_rows([table])]
    return write_workbook(
        path,
        [
            _sheet("Replies", table.names, rows),
            Sheet(
                name="Fields",
                rows=[
                    [(c, _HEAD) for c in FIELDS_COLUMNS[2:]],
                    *[[(f[c], _TEXT) for c in FIELDS_COLUMNS[2:]] for f in fields],
                ],
                widths=(24.0, 10.0, 90.0, 60.0),
                protect=False,
            ),
            Sheet(
                name="Read me",
                rows=[[("Read me", _HEAD)], *[[(line, _TEXT)] for line in read_me]],
                widths=(120.0,),
                protect=False,
            ),
        ],
    )
