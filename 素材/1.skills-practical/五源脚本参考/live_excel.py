import json
from pathlib import Path
import sys
from openpyxl import load_workbook

header_row = int(sys.argv[3])
book = load_workbook(sys.argv[1], read_only=True, data_only=True)
result = {}
for sheet in book:
    rows = sheet.iter_rows(min_row=header_row, values_only=True)
    headers = next(rows)
    result[sheet.title] = [
        dict(row=n, **{h: v for h, v in zip(headers, cells) if h})
        for n, cells in enumerate(rows, header_row + 1)
        if any(v is not None for v in cells)
    ]
book.close()
Path(sys.argv[2]).write_text(json.dumps(result, ensure_ascii=False, default=str), encoding="utf-8")
