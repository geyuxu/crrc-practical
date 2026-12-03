import csv
import json
from pathlib import Path
import sys

with Path(sys.argv[1]).open('r', encoding='utf-8-sig') as source:
    rows = list(csv.DictReader(source))

Path(sys.argv[2]).write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding='utf-8')
