import json
from pathlib import Path
import sys
from pypdf import PdfReader
from classroom_ocr import scan_image

pages = []
for n, page in enumerate(PdfReader(sys.argv[1]).pages, 1):
    text = (page.extract_text() or "").strip()
    result = {"page": n, "text": text}
    if not text:
        if len(page.images) != 1:
            raise ValueError(f"第 {n} 页需核对扫描图层")
        result["ocr"] = scan_image(page.images[0].data)
    pages.append(result)
Path(sys.argv[2]).write_text(json.dumps(pages, ensure_ascii=False), encoding="utf-8")
