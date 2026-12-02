from __future__ import annotations

from collections import Counter

from .classify import CATEGORIES

LABELS = {
    "interested": "Interested",
    "review_copy": "Review copy requests",
    "declined": "Declined (polite no)",
    "opt_out": "Opt-outs (suppressed)",
    "bounce": "Bounces (suppressed)",
    "out_of_office": "Out of office",
    "other": "Needs a human look",
}
ACTION = {
    "interested": "Reply today.",
    "review_copy": "Send the copy, note it in your tracker.",
    "declined": "Close the thread. No follow-up.",
    "opt_out": "Added to the suppression list. Do not email again.",
    "bounce": "Address removed from future sends.",
    "out_of_office": "Retry after they are back.",
    "other": "Read it yourself.",
}
ORDER = ["interested", "review_copy", "other", "out_of_office", "declined", "opt_out", "bounce"]


def summarize(rows: list[dict]) -> Counter:
    return Counter(r["category"] for r in rows)


def to_markdown(rows: list[dict], newly_suppressed: list[str]) -> str:
    counts = summarize(rows)
    out = ["# Reply triage report", "", f"{len(rows)} replies sorted.", "", "| Bucket | Count | What to do |", "|---|---:|---|"]
    for c in ORDER:
        out.append(f"| {LABELS[c]} | {counts.get(c, 0)} | {ACTION[c]} |")
    for c in ORDER:
        group = [r for r in rows if r["category"] == c]
        if not group:
            continue
        out += ["", f"## {LABELS[c]} ({len(group)})", ""]
        for r in group:
            why = "; ".join(r["reasons"][:2])
            out.append(f"- `{r['from']}` | {r['subject'][:60]} | {r['confidence']:.2f} ({r['source']}: {why})")
    out += ["", "## Suppression list", ""]
    if newly_suppressed:
        out += [f"Added {len(newly_suppressed)}:", ""] + [f"- {a}" for a in sorted(newly_suppressed)]
    else:
        out.append("No new addresses added.")
    return "\n".join(out) + "\n"
