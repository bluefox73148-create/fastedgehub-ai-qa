from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Any

import pandas as pd
from pandas.errors import EmptyDataError, ParserError
from fastapi import HTTPException, UploadFile, status

SUPPORTED_FILE_TYPES = {
    ".xlsx": "xlsx",
    ".csv": "csv",
    ".tsv": "tsv",
}


async def parse_upload_file(file: UploadFile) -> dict[str, Any]:
    """Parse an uploaded translation table and return metadata plus a small preview."""

    metadata, _dataframe = await parse_upload_dataframe(file)
    return metadata


async def parse_upload_dataframe(file: UploadFile) -> tuple[dict[str, Any], pd.DataFrame]:
    """Parse an upload once and return both response metadata and the DataFrame.

    QA checks reuse the DataFrame so upload parsing, validation, and error handling stay
    consistent across `/upload` and QA endpoints.
    """

    filename = file.filename or ""
    extension = Path(filename).suffix.lower()

    if extension not in SUPPORTED_FILE_TYPES:
        supported = ", ".join(sorted(SUPPORTED_FILE_TYPES))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{extension or 'unknown'}'. Supported types: {supported}.",
        )

    content = await file.read()
    if not content or not content.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    dataframe = _read_dataframe(content, extension)
    if dataframe.empty and len(dataframe.columns) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file does not contain any readable columns.",
        )

    metadata = {
        "filename": filename,
        "file_type": SUPPORTED_FILE_TYPES[extension],
        "total_rows": int(len(dataframe.index)),
        "columns": [str(column) for column in dataframe.columns],
        "preview": _preview_rows(dataframe),
    }
    return metadata, dataframe


def _read_dataframe(content: bytes, extension: str) -> pd.DataFrame:
    """Read bytes into a DataFrame using the parser that matches the extension."""

    buffer = BytesIO(content)

    try:
        if extension == ".xlsx":
            return pd.read_excel(buffer, engine="openpyxl")
        if extension == ".csv":
            return pd.read_csv(buffer)
        if extension == ".tsv":
            return pd.read_csv(buffer, sep="\t")
    except EmptyDataError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty or does not contain tabular data.",
        ) from exc
    except (ParserError, ValueError, OSError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unable to parse uploaded file. Please verify the file format and contents. {exc}",
        ) from exc
    except Exception as exc:  # pandas/openpyxl raise different exceptions per malformed input.
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unexpected upload parsing failure: {exc}",
        ) from exc

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Unsupported file parser.",
    )


def _preview_rows(dataframe: pd.DataFrame) -> list[dict[str, Any]]:
    """Convert the first five rows into JSON-safe dictionaries."""

    rows: list[dict[str, Any]] = []
    for record in dataframe.head(5).to_dict(orient="records"):
        rows.append({str(key): _json_safe_value(value) for key, value in record.items()})
    return rows


def _json_safe_value(value: Any) -> Any:
    """Normalize pandas/numpy values so FastAPI can serialize the preview safely."""

    if pd.isna(value):
        return None
    if hasattr(value, "item"):
        return value.item()
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value
