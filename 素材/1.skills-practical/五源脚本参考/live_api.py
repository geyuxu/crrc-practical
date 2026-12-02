import json
from pathlib import Path
import sys
from urllib.request import urlopen

with urlopen(sys.argv[1], timeout=4) as response:
    data = json.load(response)
Path(sys.argv[2]).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
