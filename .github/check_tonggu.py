"""Ask the running app for one page with line positions. Temporary check."""
import base64
import json
import sys
import time
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8095"


def call(path, body=None, timeout=10):
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(BASE + path, data, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            return res.status, json.load(res)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


start = time.time()
while True:
    try:
        _, found = call("/v1/engines")
        break
    except OSError:
        if time.time() - start > 300:
            sys.exit("the app did not open its port in 5 minutes")
        time.sleep(1)
print(f"port open after {time.time() - start:.0f}s")
engines = found.get("engines", found) if isinstance(found, dict) else found
engine = next(e for e in engines if "tonggu" in e["id"])
print(engine["id"], engine.get("modes"), engine.get("modes_ready"))
with open(sys.argv[1], "rb") as f:
    image = base64.b64encode(f.read()).decode()
start = time.time()
status, res = call("/v1/ocr", {"engine": engine["id"], "image": image, "mode": "lines"}, 3600)
with open("result.json", "w", encoding="utf-8") as f:
    json.dump({"status": status, "result": res}, f, ensure_ascii=False, indent=1)
if status != 200:
    sys.exit(f"HTTP {status}: {res}")
lines = res["lines"]
placed = sum(1 for ln in lines if ln.get("box"))
print(f"{time.time() - start:.0f}s, {len(lines)} lines, {placed} with a box")
for ln in lines:
    print(ln.get("box"), ln["text"])
if not placed:
    sys.exit("no line has a box")
