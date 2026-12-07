"""Corpus-wide person registry.

One volume rarely knows the full name behind a reviewer the TOC names by
surname only ("(Hartinger)", "(Wurster)") or by initials ("A. Leidl"):
the volume's contributor list helps where it exists, but most volumes of
the 1980s and 1990s have none. Across the 64 volumes, though, the same
people write articles under their full names. The registry collects those
full names with the years they occur in, and completes a partial name
when exactly one registered person fits it — preferring people active in
the years around the volume.

The registry file (``data/person_registry.tsv``) is built from a first
pass over the corpus with ``scripts/build_person_registry.py``; columns are
``name``, ``years`` (comma-separated publication years) and ``count``.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import re

from .names import PARTICLES, _is_initial, _tokens, name_key, surname_key

REGISTRY_PATH = Path(__file__).resolve().parent.parent / "data" / "person_registry.tsv"

# A person counts as active in a volume's year if registered within this
# many years of it.
WINDOW = 12


def is_complete(name: str) -> bool:
    """A full name: a given name that is not just an initial, and a surname."""
    toks = [t for t in _tokens(name) if t.lower() not in PARTICLES]
    return len(toks) >= 2 and not _is_initial(toks[0])


def _initials(name: str) -> List[str]:
    toks = [t for t in _tokens(name)[:-1] if t.lower() not in PARTICLES]
    out = []
    for t in toks:
        for part in t.replace(".", ". ").replace("-", " ").split():
            part = part.strip(".")
            if part:
                out.append(part[0].lower())
    return out


class PersonRegistry:
    def __init__(self, rows: Iterable[Tuple[str, List[int]]] = ()):
        self._by_surname: Dict[str, Dict[str, Counter]] = defaultdict(dict)
        # spellings that differ only in hyphens/spaces ("Hans-Karl" /
        # "Hans Karl") are one person, shown in the most frequent spelling
        self._forms: Dict[str, Counter] = {}
        self._display: Dict[str, str] = {}
        for name, years in rows:
            self.add(name, years)

    @staticmethod
    def _form_key(name: str) -> str:
        return re.sub(r"[^a-z]", "", name_key(name))

    def add(self, name: str, years: Iterable[int]) -> None:
        if not is_complete(name):
            return
        years = [int(y) for y in years]
        sk, fk = surname_key(name), self._form_key(name)
        forms = self._forms.setdefault(fk, Counter())
        forms[name] += len(years) or 1
        old = self._display.get(fk)
        new = forms.most_common(1)[0][0]
        bucket = self._by_surname[sk]
        c = bucket.pop(old, Counter()) if old else Counter()
        c.update(years)
        bucket[new] = c
        self._display[fk] = new

    @classmethod
    def load(cls, path: Path = REGISTRY_PATH) -> "PersonRegistry":
        reg = cls()
        if not Path(path).exists():
            return reg
        for line in Path(path).read_text(encoding="utf-8").splitlines()[1:]:
            parts = line.split("\t")
            if len(parts) < 2 or not parts[0]:
                continue
            reg.add(parts[0], [int(y) for y in parts[1].split(",") if y.strip()])
        return reg

    def write(self, path: Path) -> None:
        lines = ["name\tyears\tcount"]
        for sk in sorted(self._by_surname):
            for name, years in sorted(self._by_surname[sk].items()):
                ys = sorted(years.elements())
                lines.append(f"{name}\t{','.join(map(str, ys))}\t{len(ys)}")
        Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")

    def __len__(self) -> int:
        return sum(len(v) for v in self._by_surname.values())

    def canonical(self, name: str) -> str:
        """The fullest registered form of a complete name that differs only
        in its middle names ("Herbert Wurster" → "Herbert W. Wurster",
        "Peter C. Hartmann" → "Peter Claus Hartmann"), if there is exactly
        one; otherwise ``name``."""
        name = self._display.get(self._form_key(name), name)
        toks = [t for t in _tokens(name) if t.lower() not in PARTICLES]
        if len(toks) < 2:
            return name
        first, middle = toks[0].lower(), toks[1:-1]
        cands = []
        for n in self._by_surname.get(surname_key(name), {}):
            nt = [t for t in _tokens(n) if t.lower() not in PARTICLES]
            if n == name or nt[0].lower() != first:
                continue
            nm = nt[1:-1]
            if len(nm) < len(middle):
                continue
            # every middle name of ``name`` must be matched, in order, by
            # the same name or its initial
            ok, j = True, 0
            for m in middle:
                while j < len(nm) and not (nm[j].lower() == m.lower() or (
                        _is_initial(m) and nm[j][:1].lower() == m[:1].lower())
                        or (_is_initial(nm[j]) and m[:1].lower() == nm[j][:1].lower())):
                    j += 1
                if j == len(nm):
                    ok = False
                    break
                j += 1
            if ok and (len(nm) > len(middle) or sum(not _is_initial(x) for x in nm)
                       > sum(not _is_initial(x) for x in middle)):
                cands.append(n)
        if not cands:
            return name
        best = max(cands, key=lambda n: (len(_tokens(n)), sum(not _is_initial(t) for t in _tokens(n)),
                                         sum(self._by_surname[surname_key(n)][n].values())))
        # all candidates must be compatible with the fullest one
        bt = [t.lower() for t in _tokens(best)]
        if any(_tokens(c)[0].lower() != bt[0] for c in cands):
            return name
        bi = _initials(best)
        if any(_initials(c) != bi[:len(_initials(c))] for c in cands):
            return name
        return best

    def resolve(self, name: str, year: Optional[int] = None) -> str:
        """Complete a surname-only or initials-only ``name``; a complete
        name, or one that fits several people equally well, is returned
        unchanged (see :meth:`canonical` for middle-name variants)."""
        if not name:
            return name
        if is_complete(name):
            return self.canonical(name)
        cands = self._by_surname.get(surname_key(name), {})
        if not cands:
            return name
        inits = _initials(name)
        if inits:
            cands = {n: c for n, c in cands.items()
                     if _initials(n)[:len(inits)] == inits}
        if len(cands) == 1:
            return self.canonical(next(iter(cands)))
        if not cands or year is None:
            return name
        near = {n: sum(v for y, v in c.items() if abs(y - year) <= WINDOW)
                for n, c in cands.items()}
        ranked = sorted(near.items(), key=lambda kv: -kv[1])
        if ranked[0][1] == 0:
            return name
        if len(ranked) == 1 or ranked[1][1] == 0 or ranked[0][1] >= 3 * ranked[1][1]:
            return self.canonical(ranked[0][0])
        return name


@lru_cache(maxsize=1)
def default_registry() -> PersonRegistry:
    return PersonRegistry.load()
