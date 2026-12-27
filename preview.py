"""Capture offline examples using only checked-in synthetic inputs."""
import argparse
import json
import re

from app import EXAMPLES, configure, engine
from runtime import ROOT


def traces():
    parser = argparse.ArgumentParser()
    configure(parser)
    options = parser.parse_args([])
    if hasattr(options, "db"):
        options.db = ":memory:"
    ask = engine(options)
    return {question: ask(question) for question in EXAMPLES}


def encode(records):
    return json.dumps(records, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true", help="Rebuild offline examples")
    cli.add_argument("--check", action="store_true", help="Check committed examples against the pipeline")
    args = cli.parse_args()
    records = traces()
    if args.record or args.check:
        path = ROOT / "index.html"
        html = path.read_text(encoding="utf-8")
        marker = re.compile(r'(<script id="records" type="application/json">)(.*?)(</script>)', re.S)
        match = marker.search(html)
        if not match:
            raise ValueError("Missing record block")
        if args.record:
            path.write_text(html[:match.start(2)] + encode(records) + html[match.end(2):], encoding="utf-8")
        elif json.loads(match[2]) != records:
            raise SystemExit("Demo data drift. Inspect the changes and run python preview.py --record.")
    else:
        print(json.dumps(records, ensure_ascii=False, indent=2))
