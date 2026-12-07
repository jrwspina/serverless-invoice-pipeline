import json
import sys
from pathlib import Path

import requests

REPO_ROOT = Path(__file__).resolve().parent.parent
JSON_PATH = REPO_ROOT / "resp.json"

if len(sys.argv) != 2:
    print("usage: python scripts/upload.py <path-to-pdf>")
    sys.exit(1)

pdf_path = Path(sys.argv[1])

with open(JSON_PATH, "r", encoding="utf-8") as f:
    resp = json.load(f)

upload_url, upload_fields = resp["upload_url"], resp["upload_fields"]

with open(pdf_path, "rb") as f:
    raw_pdf = f.read()

files = {"file": (pdf_path.name, raw_pdf, upload_fields["Content-Type"])}

response = requests.post(upload_url, data=upload_fields, files=files, timeout=10)

print(response.status_code)
print(response.text)
