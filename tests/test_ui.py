"""Tests for the display logic: which sources an answer cites and which course codes exist."""
from langchain_core.documents import Document

from coursegraph import ui

CATALOG = {"COMP-3150": "Database Management Systems", "COMP-2540": "Data Structures and Algorithms"}


def source(title: str, kind: str = "course", page: int = 597, text: str = "") -> Document:
    return Document(
        page_content=text or f"{title}\nBody text.",
        metadata={"title": title, "type": kind, "page": page, "source": "Undergraduate Calendar, Winter 2027"},
    )


def test_cited_numbers_are_sorted_and_ignore_numbers_with_no_passage():
    assert ui.cited_numbers("First [3], then [1][2], then [1, 3] and [9].", n_sources=3) == [1, 2, 3]
    assert ui.cited_numbers("No citations here.", n_sources=3) == []


def test_check_codes_separates_real_courses_from_invented_ones():
    known, unknown = ui.check_codes("Take COMP-2540, then COMP-3150 or COMP-3999. COMP-2540 again.", CATALOG)
    assert known == ["COMP-2540", "COMP-3150"]
    assert unknown == ["COMP-3999"]


def test_decorate_marks_codes_and_citations_and_escapes_html():
    sources = [source("COMP-3150 Database Management Systems")]
    out = ui.decorate("<b>COMP-3150</b> needs COMP-3999 [1] and see [4].", sources, CATALOG)
    assert "&lt;b>" in out                                              # model text cannot inject tags
    assert 'data-tip="Database Management Systems">COMP-3150</span>' in out
    assert 'cg-code-unknown" data-tip="No course with this code exists">COMP-3999</span>' in out
    assert ('<span class="cg-cite" data-tip="COMP-3150 Database Management Systems" '
            'data-tip-meta="Course description · page 597" data-tip-body="Body text.">1</span>') in out
    assert "[4]" in out                                                 # no fourth passage, so left as written


def test_calendar_headings_in_capitals_are_tidied():
    assert ui.tidy_title("PROGRAM AND CO-OPERATIVE EDUCATION REGULATIONS") == (
        "Program and Co-operative Education Regulations"
    )
    assert ui.tidy_title("COMPUTER SCIENCE COURSES (COMP-)") == "Computer Science Courses (COMP-)"
    assert ui.tidy_title("Bachelor of Computer Science (Honours)") == "Bachelor of Computer Science (Honours)"


def test_footer_lists_cited_sources_first_and_tucks_the_rest_away():
    sources = [source("COMP-3150 Database Management Systems"), source("COMP-2540 Data Structures and Algorithms")]
    html = ui.footer("rag", "It needs COMP-2540 [2].", sources, CATALOG)
    assert "The course code mentioned is a real course" in html
    cited, tucked = html.split('<details class="cg-more">')
    assert "COMP-2540 Data Structures" in cited and "COMP-3150 Database" not in cited
    assert "1 more source read, not used in the answer" in tucked and "COMP-3150 Database" in tucked


def test_baseline_footer_warns_about_invented_codes_and_shows_no_sources():
    html = ui.footer("baseline", "You need COMP-3999 first.", [], CATALOG)
    assert "1 course code does not exist:" in html and "COMP-3999" in html
    assert "cg-sources" not in html and "no official sources" in html


def test_codes_written_with_a_space_are_checked_too():
    known, unknown = ui.check_codes("Take COMP 2540, then COMP3999, in FALL 2026.", CATALOG)
    assert known == ["COMP-2540"] and unknown == ["COMP-3999"]
    out = ui.decorate("You need COMP 3999 in FALL 2026.", [], CATALOG)
    assert 'cg-code-unknown" data-tip="No course with this code exists">COMP 3999</span>' in out
    assert "FALL 2026" in out and out.count("<span") == 1


def test_citation_excerpt_is_cut_at_a_word_and_skips_the_title_line():
    long_text = "COMP-3150. Database Management Systems\n" + "relational model " * 30
    excerpt = ui.source_excerpt(source("COMP-3150 Database Management Systems", text=long_text))
    assert excerpt.startswith("relational model") and excerpt.endswith("...")
    assert len(excerpt) <= 193 and "COMP-3150" not in excerpt


def test_interface_text_avoids_internal_words():
    sources = [source("COMP-3150 Database Management Systems"), source("COMP-2540 Data Structures and Algorithms")]
    shown = ui.label("rag", 6) + ui.label("baseline") + ui.hero(116, 345, 14, "Updated for Winter 2027")
    shown += ui.footer("rag", "It needs COMP-2540 [2].", sources, CATALOG) + ui.footer("baseline", "COMP-3999", [], CATALOG)
    import re

    visible = re.sub(r"<[^>]+>", " ", shown)                                 # the text a student reads, not the markup
    visible = visible.replace("Undergraduate Calendar, Winter 2027", "")     # the source document's own title
    assert "passage" not in visible.lower() and "calendar" not in visible.lower() and "retriev" not in visible.lower()
