"""Heuristics tuned on the Chandra interim files of all 64 volumes
(TOC rows, TOC page roles, early-volume name forms, person registry)."""

from pjb_pipeline.structure.layout import _REVIEW_CITATION
from pjb_pipeline.structure.names import (
    base_given_names, parse_byline, split_entry, titlecase_caps_surnames,
)
from pjb_pipeline.structure.persons import PersonRegistry
from pjb_pipeline.structure.toc import (
    collect_toc_tokens, parse_toc_structure, tokens_from_toc_block,
)

LABELS = ("AUFSÄTZE", "BERICHTE", "BUCHBESPRECHUNGEN")
G = set(base_given_names())


def _page(pn, blocks):
    return {"page_num": pn, "image_width": 1500, "image_height": 2200, "blocks": blocks}


def _b(bid, typ, text="", html=""):
    return {"id": bid, "type": typ, "bbox": [0, 0, 100, 100], "text": text, "html": html}


def _table(*rows):
    return "<table>" + "".join(
        "<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</table>"


class TestTocRows:
    def test_rows_pair_entry_and_page(self):
        toks = tokens_from_toc_block(_b("t", "table-of-contents", html=_table(
            ["Josef OSWALD, Dr. jur. Carl Sittler gewidmet .....", "5"],
            ["Carl SITTLER, Erinnerungen .....", "9"])))
        assert [(t["kind"], t["text"], t["page"]) for t in toks] == [
            ("entry", "Josef OSWALD, Dr. jur. Carl Sittler gewidmet", "5"),
            ("entry", "Carl SITTLER, Erinnerungen", "9")]

    def test_plate_rows_are_skipped(self):
        toks = tokens_from_toc_block(_b("t", "table-of-contents", html=_table(
            ["14", "Passau-St. Severin. Schädel des Mannes . . . . .", "Tafel X"],
            ["10", "Gnadenbild in Bodenmais . . . . .", "Tafel VI", "224"],
            ["Marcus-Säule: Szene 16 .....", "Tafel I"])))
        assert all(t["kind"] == "skip" for t in toks)

    def test_continuation_line_joins_next_row(self):
        toks = tokens_from_toc_block(_b("t", "table-of-contents", html=_table(
            ["Wilhelm Hanisch, König Wenzel von Böhmen", ""],
            ["Studien zur Geschichte seiner Regierung . . . . .", "5"],
            ["BERICHTE"],
            ["Anzeigen"],
            ["Hans Huber, Ein Bericht .....", "77"])))
        kinds = [(t["kind"], t["text"]) for t in toks]
        assert kinds[0] == ("entry", "Wilhelm Hanisch, König Wenzel von Böhmen "
                                     "Studien zur Geschichte seiner Regierung")
        assert ("header", "BERICHTE") in kinds and ("subheader", "Anzeigen") in kinds


class TestTocPageRoles:
    def _volume(self):
        return [
            _page(300, [_b("h", "section-header", "Neuerscheinungen zur Geschichte Niederbayerns"),
                        _b("c", "text", "Zusammengestellt von Alois Riesinger"),
                        _b("s", "section-header", "Inhaltsübersicht"),
                        _b("t", "table-of-contents", "x", _table(["1. Ortsgeschichte .....", "301"]))]),
            _page(340, [_b("h", "section-header", "VERZEICHNIS DER ABBILDUNGEN"),
                        _b("t", "table-of-contents", "x", _table(["1", "Altar . . .", "Tafel I"]))]),
            _page(341, [_b("h", "section-header", "I N H A L T"),
                        _b("t", "table-of-contents", "x", _table(
                            ["Josef OSWALD, Die Bibliothek .....", "5"],
                            ["Alois Riesinger, Neuerscheinungen .....", "300"]))]),
        ]

    def test_main_toc_is_the_inhalt_page_not_the_first_toc_page(self):
        toc = parse_toc_structure(tokens=collect_toc_tokens(self._volume(), LABELS),
                                  known_sections=LABELS)
        assert [e.page for e in toc.entries] == [5, 300]
        assert toc.entries[0].authors == ["Josef Oswald"]

    def test_bibliography_overview_is_a_subtoc_not_articles(self):
        toc = parse_toc_structure(tokens=collect_toc_tokens(self._volume(), LABELS),
                                  known_sections=LABELS)
        assert len(toc.subtocs) == 1
        sub = toc.subtocs[0]
        assert sub["pdf_page"] == 300 and sub["compiler"] == "Alois Riesinger"
        assert sub["parts"] == [{"title": "1. Ortsgeschichte", "page": 301}]

    def test_reviewer_group_line(self):
        pages = [_page(1, [_b("h", "section-header", "INHALT"),
                           _b("t", "table-of-contents", "x", _table(
                               ["(Rezensenten: Albrecht AIGN — Karl WILD — M. K. — Paul PRAXL) .....", "227"]))])]
        toc = parse_toc_structure(tokens=collect_toc_tokens(pages, LABELS), known_sections=LABELS)
        e = toc.entries[0]
        assert e.title == "Buchbesprechungen"
        assert e.authors == ["Albrecht Aign", "Karl Wild", "Paul Praxl"]


class TestEarlyNameForms:
    def test_caps_surname(self):
        assert titlecase_caps_surnames("Heinrich L. WERNECK, Das Kräuterbuch") == \
            "Heinrich L. Werneck, Das Kräuterbuch"
        assert titlecase_caps_surnames("HEIMATLICHES SCHRIFTTUM") == "HEIMATLICHES SCHRIFTTUM"

    def test_all_caps_name_before_mixed_case_title(self):
        assert split_entry("JOSEF OSWALD, Die Gedichte des Abtes", G).authors == ["Josef Oswald"]
        assert split_entry("DUŠAN LUDVIK, Zum Sinnbild im Marienlied", G).authors == ["Dušan Ludvik"]

    def test_part_label_is_no_reviewer(self):
        e = split_entry("Maximilian HARTMANN, Kirchen im Landkreis Altötting (II. Teil)", G)
        assert e.authors == ["Maximilian Hartmann"] and not e.is_review

    def test_order_suffixes_dropped(self):
        assert split_entry("P. Norbert Backmund, O. Praem., Das Kloster Windberg", G).authors == \
            ["Norbert Backmund"]
        assert split_entry("P. Wilhelm FINK OSB., Der Altbesitz", G).authors == ["Wilhelm Fink"]

    def test_caps_bylines(self):
        assert parse_byline("GERALD KAINZ/ARMIN RATUSNY", G) == ["Gerald Kainz", "Armin Ratusny"]
        assert parse_byline("HERMANN FISCHER und THEODOR WOHNHAAS", G) == \
            ["Hermann Fischer", "Theodor Wohnhaas"]
        assert parse_byline("ERICH DONAUBAUER 1)", G) == ["Erich Donaubauer"]


def test_review_citation_is_never_a_footnote():
    assert _REVIEW_CITATION.match("Harry Slapnicka, OBERÖSTERREICH – DIE POLITISCHE "
                                  "FÜHRUNGSSCHICHT 1918 BIS 1938 (Beiträge …)")
    assert not _REVIEW_CITATION.match("12 Vgl. Hans Huber, Geschichte des Bistums, S. 4.")


class TestPersonRegistry:
    def _reg(self):
        return PersonRegistry([
            ("Walter Hartinger", [1980, 1985, 1990]), ("Peter Claus Hartmann", [1990]),
            ("Maximilian Hartmann", [1958]), ("Hans Karl Moritz", [1958] * 7),
            ("Hans-Karl Moritz", [1960] * 4), ("Herbert W. Wurster", [1990] * 5),
            ("Herbert Wurster", [2009]), ("Hans Müller", [1990]), ("Heribert Müller", [1990]),
        ])

    def test_surname_and_initials(self):
        r = self._reg()
        assert r.resolve("Hartinger", 1990) == "Walter Hartinger"
        assert r.resolve("H. K. Moritz", 1973) == "Hans Karl Moritz"
        assert r.resolve("H. Müller", 1990) == "H. Müller"          # ambiguous
        assert r.resolve("Hartmann", 1960) == "Maximilian Hartmann"  # active then
        assert r.resolve("Hartmann", 1975) == "Hartmann"             # both near

    def test_complete_names_only_gain_middle_names(self):
        r = self._reg()
        assert r.resolve("Herbert Wurster", 2009) == "Herbert W. Wurster"
        assert r.resolve("Hans-Karl Moritz", 1960) == "Hans Karl Moritz"
        assert r.resolve("Hans Müller", 1990) == "Hans Müller"
