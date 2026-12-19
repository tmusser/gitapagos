"""Portable run receipts. Only static, bundled assets go into the page markup."""

import json
from pathlib import Path
from tempfile import mkdtemp

UI = Path(__file__).parent / "ui"


def render(report, *, demo=False):
    def asset(name):
        return (UI / name).read_text(encoding="utf-8")

    # No embedded data can terminate the inert application/json script tag.
    data = json.dumps(report, ensure_ascii=True, allow_nan=False).replace(
        "<", r"\u003c"
    )
    return (
        asset("report.html")
        .replace("{{engine}}", "Offline demo" if demo else report["engine"])
        .replace("{{style}}", asset("style.css"))
        .replace("{{island}}", asset("island.svg"))
        .replace("{{script}}", asset("report.js"))
        .replace("{{data}}", data)
    )


def save(report, out=None, *, demo=False):
    page = render(report, demo=demo)
    if out is None:
        folder = Path(".gitapagos")
        folder.mkdir(exist_ok=True)
        out = Path(mkdtemp(prefix=report["fingerprint"][:8] + "-", dir=folder))
    else:
        out = Path(out)
        out.mkdir(mode=0o700, parents=True, exist_ok=False)
    (out / "run.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (out / "report.html").write_text(page, encoding="utf-8")
    if report["ready"]:
        trial = report["trials"][report["winner"]]
        (out / "candidate.patch").write_bytes(trial["patch"].encode())
    return out
