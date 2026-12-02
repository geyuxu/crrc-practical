"""Read the five classroom evidence sources without modifying them."""

import csv
from bisect import bisect_right
from contextlib import closing
import json
from pathlib import Path, PurePosixPath
import re
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from xml.etree import ElementTree as ET
from zipfile import ZipFile


NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
SITE, ASSET, POINT, CONDITION = "F01", "P-101", "B01", "常规供水"
SHIFT_START, SHIFT_END, CUTOFF = "2026-10-13 08:00", "2026-10-13 12:00", "2026-10-13 12:05"


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def read_workbook(path):
    with ZipFile(path) as archive:
        workbook = ET.fromstring(archive.read("xl/workbook.xml"))
        relationships = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        targets = {node.get("Id"): node.get("Target") for node in relationships}
        shared = []
        if "xl/sharedStrings.xml" in archive.namelist():
            strings = ET.fromstring(archive.read("xl/sharedStrings.xml"))
            shared = ["".join(n.text or "" for n in item.findall(".//s:t", NS))
                      for item in strings.findall("s:si", NS)]
        result = {}
        for sheet in workbook.findall("s:sheets/s:sheet", NS):
            target = targets[sheet.get(f"{{{NS['r']}}}id")]
            member = target.lstrip("/") if target.startswith("/") else str(PurePosixPath("xl", target))
            worksheet = ET.fromstring(archive.read(member))
            rows = {}
            for row in worksheet.findall("s:sheetData/s:row", NS):
                number = int(row.get("r"))
                row_cells = {}
                for cell in row.findall("s:c", NS):
                    col = cell.get("r").rstrip("0123456789")
                    value = cell.findtext("s:v", namespaces=NS)
                    if cell.get("t") == "s":
                        value = shared[int(value)]
                    elif cell.get("t") == "inlineStr":
                        value = "".join(n.text or "" for n in cell.findall(".//s:t", NS))
                    row_cells[col] = value
                if any(value not in (None, "") for value in row_cells.values()):
                    rows[number] = row_cells
            headers = rows[4]
            result[sheet.get("name")] = [dict(row=number, **{title: row.get(col) for col, title in headers.items() if title})
                                         for number, row in rows.items() if number > 4]
    return result


OCR_DIGITS = str.maketrans({"O": "0", "I": "1", "L": "1"})
SCAN_COLUMNS = (266, 508, 710, 975, 1240)


def read_ocr_measurement(value, required):
    if value in {"", "-", "–", "—"} and not required:
        return None
    if not re.fullmatch(r"\d{1,3}\.\d", value):
        raise ValueError(f"测量数值待原图复核：{value!r}")
    return float(value)


def parse_scan_row(row, page, engine):
    columns = [[] for _ in range(6)]
    for word in sorted(row["words"], key=lambda item: item["x"]):
        columns[bisect_right(SCAN_COLUMNS, word["x"])].append(word["text"])
    raw = [" ".join(column) for column in columns]
    record, time, point, vibration, temperature, item = ("".join(value.upper().split()) for value in raw)
    record = record[:1] + record[1:].translate(OCR_DIGITS)
    point = point[:1] + point[1:].translate(OCR_DIGITS)
    time = time.translate(OCR_DIGITS)
    try:
        if record != f'R{row["row"]:02}' or point not in {"B01", "B02"}:
            raise ValueError("记录编号或测点待原图复核")
        if not re.fullmatch(r"(?:0\d|1\d|2[0-3]):[0-5]\d", time) or item not in {"VIB", "TEMP", "CHECK"}:
            raise ValueError("时间或记录项目待原图复核")
        vibration = read_ocr_measurement(vibration.removesuffix("MM/S"), item in {"VIB", "CHECK"})
        temperature = read_ocr_measurement(temperature, item == "TEMP")
    except ValueError as error:
        raise ValueError(f'扫描件第 {page} 页第 {row["row"]} 行：{error}。OCR 原文 {raw}') from error
    return dict(id=record, page=page, time=time, point=point, item=item, vibration=vibration,
                temperature=temperature, extraction=engine, ocr_raw=raw)


def recognize_with_powershell(raster):
    driver = Path(__file__).with_name("scan_ocr.ps1")
    try:
        process = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-File", str(driver), str(raster)],
            capture_output=True, check=True, text=True, encoding="utf-8", errors="replace", timeout=35,
        )
    except FileNotFoundError as error:
        raise RuntimeError("课堂扫描件识别需要 Windows PowerShell") from error
    return json.loads(process.stdout)


def read_pdf(path, *, recognize=recognize_with_powershell):
    try:
        from pypdf import PdfReader
    except ModuleNotFoundError as error:
        raise RuntimeError("请在课程 Python 环境安装 requirements.txt 中的 pypdf") from error

    records = []
    with TemporaryDirectory(prefix="inspection-ocr-") as scratch:
        for number, page in enumerate(PdfReader(path).pages, 1):
            objects = page["/Resources"]["/XObject"].get_object()
            images = [ref.get_object() for ref in objects.values() if ref.get_object().get("/Subtype") == "/Image"]
            if len(images) != 1 or not (jpeg := images[0].get_data()).startswith(b"\xff\xd8"):
                raise ValueError(f"第 {number} 页需要一张 JPEG 扫描图")
            raster = Path(scratch) / f"page-{number}.jpg"
            raster.write_bytes(jpeg)
            try:
                recognition = recognize(raster)
            except subprocess.CalledProcessError as error:
                raise RuntimeError(f"扫描件第 {number} 页 OCR 失败：{error.stderr.strip()}") from error
            records.extend(parse_scan_row(row, number, recognition["engine"]) for row in recognition["rows"])
    if len(records) != 14 or len({row["id"] for row in records}) != 14:
        raise ValueError("请对照扫描件复核 14 条记录的完整性和编号")
    return records


def query_history(path):
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        return [dict(row) for row in conn.execute(
            """SELECT event_id, site, asset, point, occurred_at, kind, note
               FROM events WHERE site=? AND asset=? AND point=?
               AND occurred_at>=? AND occurred_at<? ORDER BY occurred_at, event_id""",
            (SITE, ASSET, POINT, "2026-10-07 00:00", SHIFT_START),
        )]


def query_monitor(port, profile):
    url = f"http://127.0.0.1:{port}/api/live?asset={ASSET}&profile={profile}"
    with urlopen(url, timeout=4) as response:
        return json.load(response)
