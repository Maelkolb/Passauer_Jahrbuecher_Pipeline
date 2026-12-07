"""Build pjb_pipeline/data/person_registry.tsv from processed volumes.

usage: python scripts/build_person_registry.py OUT [ARTICLES_JSON ...]

Each ARTICLES_JSON is a volume's ``logs/articles.json`` (the volume year is
read from the ``pjb-NNN-YYYY`` folder name above it). Only complete names
(a written-out given name and a surname) are registered: contributors and
the authors and editors of reviewed books alike (a reviewer named
"(H. Ferihumer)" may be a book author elsewhere).

Run the structure stage once with ``person_registry: false`` to get the
first-pass article lists, build the registry, then re-run normally.
"""
import json
import re
import sys
from pathlib import Path

from pjb_pipeline.structure.persons import PersonRegistry


def main(argv):
    out = Path(argv[0])
    reg = PersonRegistry()
    for f in argv[1:]:
        m = re.search(r"pjb-\d{3}-(\d{4})", str(f))
        if not m:
            continue
        year = int(m.group(1))
        for art in json.loads(Path(f).read_text(encoding="utf-8")):
            rv = art.get("review") or {}
            for n in ((art.get("authors") or []) + (art.get("editors") or [])
                      + (rv.get("authors") or []) + (rv.get("editors") or [])):
                reg.add(n, [year])
    reg.write(out)
    print(f"{len(reg)} persons → {out}")


if __name__ == "__main__":
    main(sys.argv[1:])
