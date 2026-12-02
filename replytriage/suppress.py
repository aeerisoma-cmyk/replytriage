"""A plain-text opt-out list: one lowercase address per line, '#' for comments."""
from __future__ import annotations

import re
from pathlib import Path


def normalize(addr: str) -> str:
    addr = re.sub(r".*<([^>]+)>.*", r"\1", addr).strip().lower()
    return addr


class SuppressionList:
    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else None
        self.addresses: set[str] = set()
        if self.path and self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                line = line.split("#", 1)[0].strip()
                if line:
                    self.addresses.add(normalize(line))

    def __contains__(self, addr: str) -> bool:
        a = normalize(addr)
        return a in self.addresses or ("@" in a and "*@" + a.split("@", 1)[1] in self.addresses)

    def add(self, addr: str) -> bool:
        a = normalize(addr)
        if not a or "@" not in a or a in self.addresses:
            return False
        self.addresses.add(a)
        return True

    def save(self) -> None:
        if not self.path:
            return
        header = "# replytriage suppression list. Never email these addresses.\n"
        self.path.write_text(header + "\n".join(sorted(self.addresses)) + "\n", encoding="utf-8")
