"""从有标题区或多个工作表的 Excel 提取记录，保留工作表和原行号。

用法:
    live_excel.py <输入 XLSX> <输出 JSON> <表头行>

- <表头行> 为 1 起算的 Excel 行号，即该行是字段名所在行。
- 对每个工作表，取指定行作为表头，其下方的非空行作为记录。
- 每条记录含原始行号 `row` 以及各表头字段的值。
- 输出 JSON 以工作表名分组，并打印各表记录数与表头。
"""

import json
import sys
from datetime import date, datetime, time
from pathlib import Path

import openpyxl

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass


def to_jsonable(value):
    """把 openpyxl 返回的值转成可 JSON 序列化的值。"""
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    return value


def header_name(value, index):
    """表头单元格 -> 字段名；空值回退为 colN。"""
    if value is None:
        return f"col{index}"
    text = str(value).strip()
    return text if text else f"col{index}"


def dedupe_headers(headers):
    """重复的表头名追加 _2、_3 等后缀，避免覆盖。"""
    seen = {}
    result = []
    for name in headers:
        if name in seen:
            seen[name] += 1
            result.append(f"{name}_{seen[name]}")
        else:
            seen[name] = 1
            result.append(name)
    return result


def is_blank(values):
    return all(v is None or (isinstance(v, str) and v.strip() == "") for v in values)


def main():
    if len(sys.argv) != 4:
        print("用法: live_excel.py <输入 XLSX> <输出 JSON> <表头行>", file=sys.stderr)
        sys.exit(2)

    input_path = Path(sys.argv[1])
    output_path = Path(sys.argv[2])
    try:
        header_row = int(sys.argv[3])
    except ValueError:
        print(f"表头行必须是整数: {sys.argv[3]!r}", file=sys.stderr)
        sys.exit(2)
    if header_row < 1:
        print(f"表头行必须 >= 1: {header_row}", file=sys.stderr)
        sys.exit(2)

    try:
        workbook = openpyxl.load_workbook(input_path, data_only=True)
    except Exception as exc:
        print(f"打不开输入文件 {input_path}: {exc}", file=sys.stderr)
        sys.exit(1)

    result = {}
    summary = []
    total = 0

    for sheet in workbook.worksheets:
        headers = dedupe_headers(
            header_name(sheet.cell(header_row, col).value, col)
            for col in range(1, sheet.max_column + 1)
        )

        records = []
        for row in range(header_row + 1, sheet.max_row + 1):
            values = [sheet.cell(row, col).value for col in range(1, sheet.max_column + 1)]
            if is_blank(values):
                continue
            record = {"row": row}
            for name, value in zip(headers, values):
                record[name] = to_jsonable(value)
            records.append(record)

        result[sheet.title] = records
        summary.append((sheet.title, header_row, headers, len(records)))
        total += len(records)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"输出: {output_path}")
    print("各表记录数:")
    for title, row_no, headers, count in summary:
        print(f"  [{title}] 表头(第{row_no}行): {', '.join(headers)} -> {count} 条")
    print(f"合计: {total} 条")


if __name__ == "__main__":
    main()
