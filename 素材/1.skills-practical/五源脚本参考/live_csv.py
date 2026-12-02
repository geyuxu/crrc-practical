import csv
import json
from pathlib import Path
import sys

with Path(sys.argv[1]).open(encoding="utf-8-sig", newline="") as source:
    rows = list(csv.DictReader(source))
Path(sys.argv[2]).write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
