import logging
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from openpyxl import Workbook

from flat_file_renderers.base import BaseRenderer, ZipFileEntry
from flat_file_renderers.flat_dict_list_helper import FlatDictListHelper
from flat_file_renderers.text import replace_crlf

logger = logging.getLogger(__name__)

#: Rows an Excel worksheet holds, header included.
EXCEL_MAX_ROWS = 1_048_576
#: Longest worksheet title Excel accepts.
EXCEL_MAX_TITLE = 31


class XlsxRenderer(BaseRenderer):
    """
    Renders data as XLSX (Excel). Requires the ``xlsx`` extra (openpyxl):
    ``pip install flat-file-renderers[xlsx]``.

    The workbook is written in openpyxl's ``write_only`` mode, row by row, so memory does not
    grow with the number of rows. A sheet that would go past Excel's row limit continues in new
    sheets with the same header, titled ``<name> (2)``, ``<name> (3)`` and so on.
    """

    _extension = "xlsx"
    #: Data rows per sheet before a continuation sheet starts (Excel's limit minus the header).
    max_rows_per_sheet = EXCEL_MAX_ROWS - 1

    def render(self, context: dict[str, any], *args, **kwargs) -> Path:
        """Renders the data as XLSX and writes it into a temporary zip file on disk.

        Returns:
            Path: Path to the compressed (zip) file containing the .xlsx file.
        """
        dataset = context.get("dataset")
        wb = Workbook(write_only=True)

        if isinstance(dataset, dict) and "rows" not in dataset:
            for sheet_name, sheet_data in dataset.items():
                self._write_sheet(wb, str(sheet_name), {"dataset": sheet_data})
        else:
            self._write_sheet(wb, "Sheet", context)

        with NamedTemporaryFile(delete=False, suffix=".xlsx") as tmp:
            tmp_path = Path(tmp.name)
        wb.save(tmp_path)

        return self.write_zipfile([ZipFileEntry(zipfilealias=self.default_filename, osfilepath=tmp_path)])

    @staticmethod
    def _sheet_title(name: str, part: int) -> str:
        if part == 1:
            return name[:EXCEL_MAX_TITLE]
        suffix = f" ({part})"
        return name[: EXCEL_MAX_TITLE - len(suffix)] + suffix

    def _write_sheet(self, wb: Workbook, name: str, context: dict[str, Any]) -> None:
        rows, cols = FlatDictListHelper.stream_dataset(context)
        part = 1
        ws = wb.create_sheet(title=self._sheet_title(name, part))
        ws.append(cols)
        written = 0
        for row in rows:
            if written == self.max_rows_per_sheet:
                part += 1
                logger.info("Sheet %r reached %d rows; continuing in a new sheet.", name, written)
                ws = wb.create_sheet(title=self._sheet_title(name, part))
                ws.append(cols)
                written = 0
            # Only None becomes an empty cell: 0, 0.0 and False are values.
            ws.append([replace_crlf(str(row.get(col))) if row.get(col) is not None else "" for col in cols])
            written += 1
