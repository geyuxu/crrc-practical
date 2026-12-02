from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys

uri = Path(sys.argv[1]).resolve().as_uri() + "?mode=ro"
with closing(sqlite3.connect(uri, uri=True)) as db:
    db.row_factory = sqlite3.Row
    rows = [dict(row) for row in db.execute(sys.argv[3], sys.argv[4:])]
Path(sys.argv[2]).write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
