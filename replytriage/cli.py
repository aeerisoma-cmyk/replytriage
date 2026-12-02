from __future__ import annotations

import argparse
import csv
import email
import email.policy
import json
import sys
from pathlib import Path

from . import __version__
from .classify import bounced_address, classify
from .report import to_markdown
from .suppress import SuppressionList, normalize

SUPPRESS_CATEGORIES = {"opt_out", "bounce"}


def load_messages(path: Path) -> list[dict]:
    if path.is_dir():
        msgs = []
        for f in sorted(path.glob("*.eml")):
            m = email.message_from_bytes(f.read_bytes(), policy=email.policy.default)
            body = m.get_body(preferencelist=("plain",))
            msgs.append(
                {
                    "from": str(m.get("From", "")),
                    "subject": str(m.get("Subject", "")),
                    "body": body.get_content() if body else "",
                    "headers": {k: str(v) for k, v in m.items() if k.lower() in ("auto-submitted", "precedence", "x-autoreply")},
                    "id": f.name,
                }
            )
        return msgs
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".json":
        return json.loads(text)
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def run(args: argparse.Namespace) -> int:
    msgs = load_messages(Path(args.input))
    sup = SuppressionList(args.suppression)
    ask = None
    if args.llm:
        from .llm import refine
        ask = refine

    rows, added = [], []
    for i, m in enumerate(msgs):
        res = classify(m)
        if ask:
            res = ask(res, m)
        sender = normalize(str(m.get("from", "")))
        row = {"id": m.get("id", i), "from": sender, "subject": str(m.get("subject", "")), **res.to_dict()}
        row["already_suppressed"] = sender in sup
        rows.append(row)
        target = bounced_address(m) if res.category == "bounce" else sender
        row["suppress_address"] = target if res.category in SUPPRESS_CATEGORIES else None
        if res.category in SUPPRESS_CATEGORIES and target and sup.add(target):
            added.append(target)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "triage.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    (out / "report.md").write_text(to_markdown(rows, added), encoding="utf-8")
    with (out / "triage.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["id", "from", "subject", "category", "confidence", "source", "already_suppressed", "suppress_address"], extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    if not args.dry_run:
        sup.save()

    from .report import ORDER, LABELS, summarize
    counts = summarize(rows)
    print(f"{len(rows)} replies")
    for c in ORDER:
        print(f"  {LABELS[c]:<26}{counts.get(c, 0):>3}")
    print(f"suppression list: +{len(added)}{' (dry run, not saved)' if args.dry_run else ''}")
    return 0


def check(args: argparse.Namespace) -> int:
    """Gate a send list: print the addresses that are NOT suppressed."""
    sup = SuppressionList(args.suppression)
    kept, dropped = [], []
    for line in Path(args.list).read_text(encoding="utf-8").splitlines():
        a = line.strip()
        if not a:
            continue
        (dropped if a in sup else kept).append(a)
    for a in kept:
        print(a)
    print(f"# dropped {len(dropped)} suppressed", file=sys.stderr)
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="replytriage", description="Sort replies to outreach email and keep an opt-out list.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="classify replies")
    r.add_argument("input", help=".jsonl or .json file, or a folder of .eml files")
    r.add_argument("--suppression", default="suppression.txt", help="opt-out list file (default suppression.txt)")
    r.add_argument("--out", default="triage-out", help="output folder")
    r.add_argument("--llm", action="store_true", help="ask an LLM about replies the rules could not place")
    r.add_argument("--dry-run", action="store_true", help="do not write the suppression list")
    r.set_defaults(fn=run)
    c = sub.add_parser("check", help="filter a list of addresses against the suppression list")
    c.add_argument("list", help="text file, one address per line")
    c.add_argument("--suppression", default="suppression.txt")
    c.set_defaults(fn=check)
    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
