import io
import xml.etree.ElementTree as ET
import zipfile
import zlib
from typing import Any

from defusedxml.common import DefusedXmlException
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

MAX_UNCOMPRESSED_XLSX_BYTES = 25 * 1024 * 1024
MAX_ZIP_ENTRIES = 200
MAX_XLSX_ROWS = 2000
MAX_XLSX_COLS = 100

_CHUNK_SIZE = 65536
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n")
_TRIMMED_FORMULA_PREFIXES = ("=", "+", "-", "@")


class InvalidExcelError(Exception):
    """Error lanzado cuando el archivo no es un XLSX válido o contiene XML inseguro."""


class ExcelLimitError(Exception):
    """Error lanzado cuando un XLSX excede los límites de tamaño, entradas, filas o columnas."""


def sanitize_excel_cell(value: Any) -> Any:
    """Neutraliza valores de texto que podrían evaluarse como fórmulas en hojas de cálculo."""
    if isinstance(value, str) and value and (
        value[0] in _FORMULA_PREFIXES
        or value.lstrip()[:1] in _TRIMMED_FORMULA_PREFIXES
    ):
        return "'" + value
    return value


def validate_xlsx_zip(data: bytes) -> None:
    """Valida que un XLSX sea un ZIP seguro sin cifrado ni expansión desproporcionada."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            infos = zf.infolist()
            if len(infos) > MAX_ZIP_ENTRIES:
                raise ExcelLimitError(
                    f"El archivo XLSX supera el máximo de {MAX_ZIP_ENTRIES} entradas permitidas."
                )

            total_uncompressed = 0
            for info in infos:
                if info.flag_bits & 0x1:
                    raise InvalidExcelError("El archivo XLSX contiene entradas cifradas.")
                with zf.open(info, "r") as entry:
                    while True:
                        chunk = entry.read(_CHUNK_SIZE)
                        if not chunk:
                            break
                        total_uncompressed += len(chunk)
                        if total_uncompressed > MAX_UNCOMPRESSED_XLSX_BYTES:
                            raise ExcelLimitError(
                                "El archivo XLSX descomprimido supera el límite máximo permitido de 25 MB."
                            )
    except ExcelLimitError:
        raise
    except InvalidExcelError:
        raise
    except (
        zipfile.BadZipFile,
        zipfile.LargeZipFile,
        zlib.error,
        RuntimeError,
        OSError,
        EOFError,
    ) as exc:
        raise InvalidExcelError("El archivo no es un XLSX válido.") from exc


def read_xlsx_rows(data: bytes) -> list[tuple]:
    """Valida y lee las filas de la primera hoja de un archivo XLSX con límites estrictos."""
    validate_xlsx_zip(data)

    workbook = None
    try:
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        if not workbook.worksheets:
            raise InvalidExcelError("El archivo XLSX no contiene hojas.")
        sheet = workbook.worksheets[0]
        rows: list[tuple] = []
        for row in sheet.iter_rows(values_only=True):
            if len(row) > MAX_XLSX_COLS:
                raise ExcelLimitError(
                    f"El archivo XLSX supera el límite máximo de {MAX_XLSX_COLS} columnas."
                )
            if len(rows) >= MAX_XLSX_ROWS:
                raise ExcelLimitError(
                    f"El archivo XLSX supera el límite máximo de {MAX_XLSX_ROWS} filas."
                )
            rows.append(row)
        return rows
    except (ExcelLimitError, InvalidExcelError):
        raise
    except (
        InvalidFileException,
        DefusedXmlException,
        ET.ParseError,
        OSError,
        zipfile.BadZipFile,
        zipfile.LargeZipFile,
        KeyError,
        ValueError,
    ) as exc:
        raise InvalidExcelError("El archivo no es un XLSX válido.") from exc
    finally:
        if workbook is not None:
            workbook.close()
