"""Parser tests. The requisite strings are copied from the Winter 2027 calendar."""
from coursegraph.ingest.courses import parse_courses, parse_requisites
from coursegraph.ingest.pdf_text import Line, join_lines
from coursegraph.ingest.sections import chunk_section, parse_sections


def body(text: str, page: int = 1) -> Line:
    return Line(text, page, 10.5, False)


def bold(text: str, page: int = 1) -> Line:
    return Line(text, page, 10.5, True)


def test_join_lines_keeps_course_codes_broken_across_lines():
    assert join_lines(["(Prerequisite: COMP-", "1000 and COMP-1400.)"]) == "(Prerequisite: COMP-1000 and COMP-1400.)"


def test_prerequisite_with_nested_parentheses():
    r = parse_requisites(
        "Topics include recursion. (Prerequisite: COMP-1000 (or MATH-1720) and COMP-1400.) "
        "(3 lecture and 1.5 laboratory hours a week)."
    )
    assert r["prerequisites"] == "COMP-1000 (or MATH-1720) and COMP-1400"
    assert r["prerequisite_codes"] == ["COMP-1000", "MATH-1720", "COMP-1400"]
    assert not r["prerequisites_ambiguous"]


def test_prerequisite_note_that_is_never_closed():
    r = parse_requisites(
        "An overview of applied AI. (Prerequisites: COMP-2540 and (STAT-2910 or STAT-2920) (3 lecture hours a week)"
    )
    assert r["prerequisites"] == "COMP-2540 and (STAT-2910 or STAT-2920)"


def test_prerequisite_without_colon_or_full_stop():
    assert parse_requisites("(Prerequisites COMP-1047 and COMP-2057.) (3 lecture hours)")["prerequisites"] == (
        "COMP-1047 and COMP-2057"
    )
    assert parse_requisites("(Prerequisite: COMP-2067) (May not be used...)")["prerequisites"] == "COMP-2067"


def test_mixed_and_or_is_flagged_as_ambiguous():
    r = parse_requisites("(Prerequisites: COMP-2540 and COMP-2560 or COMP-2650.)")
    assert r["prerequisites_ambiguous"]


def test_recommended_corequisite_and_antirequisite():
    r = parse_requisites(
        "(Prerequisite: COMP-2120, COMP-2540 or COMP-2547, COMP-2560 and COMP-2650. "
        "Recommended corequisite: COMP-3300.) (Antirequisite: COMP-4960.)"
    )
    assert r["prerequisites"] == "COMP-2120, COMP-2540 or COMP-2547, COMP-2560 and COMP-2650"
    assert r["corequisites"] == "COMP-3300 (recommended)"
    assert r["antirequisite_codes"] == ["COMP-4960"]


def test_mention_of_the_word_prerequisite_is_not_a_requisite():
    r = parse_requisites("This course serves as the prerequisite for MATH-1250 and MATH-1270.")
    assert r["prerequisites"] == ""


def test_parse_courses_builds_the_prerequisite_graph():
    lines = [
        Line("COMPUTER SCIENCE", 1, 36.0, True),
        Line("COMPUTER SCIENCE COURSES (COMP-)", 1, 20.0, True),
        body("Not all courses listed below will necessarily be offered every academic year."),
        bold("COMP-1400. Introduction to Algorithms and Programming I"),
        body("Algorithm design in C. (3 lecture hours and 1.5 laboratory hours a week)."),
        bold("COMP-2547 Applied Algorithms and Data"),      # no full stop, and a wrapped title
        bold("Structures"),
        body("Continuation of programming. (Prerequisite: COMP-"),
        body("1400.) (3 lecture hours a week)", page=2),
        Line("ECONOMICS", 2, 36.0, True),
        body("Economics is the study of scarcity."),
    ]
    courses = {c.code: c for c in parse_courses(lines)}
    assert set(courses) == {"COMP-1400", "COMP-2547"}
    assert courses["COMP-2547"].title == "Applied Algorithms and Data Structures"
    assert courses["COMP-2547"].prerequisite_codes == ["COMP-1400"]
    assert courses["COMP-1400"].required_by == ["COMP-2547"]
    assert courses["COMP-1400"].department == "COMPUTER SCIENCE"
    assert "scarcity" not in courses["COMP-2547"].description


def test_sections_keep_their_heading_path_and_skip_course_lists():
    lines = [
        Line("COMPUTER SCIENCE", 1, 36.0, True),
        Line("PROGRAMS", 1, 20.0, True),
        Line("Bachelor of Computer Science (Honours Applied", 1, 16.0, True),
        Line("Computing)", 1, 16.0, True),
        bold("Degree Requirements"),
        body("Total courses: forty."),
        body("(a) COMP-1000, COMP-1400, COMP-"),
        body("1410 and two other courses"),
        body("(b) MATH-1250 (or MATH-1260)"),
        Line("COMPUTER SCIENCE COURSES (COMP-)", 2, 20.0, True),
        body("Not all courses will be offered every year.", page=2),
        bold("COMP-1400. Introduction to Algorithms and Programming I", page=2),
        body("Algorithm design in C.", page=2),
    ]
    sections = parse_sections(lines)
    assert [s.path for s in sections] == [
        ("COMPUTER SCIENCE", "PROGRAMS", "Bachelor of Computer Science (Honours Applied Computing)"),
        ("COMPUTER SCIENCE", "COMPUTER SCIENCE COURSES (COMP-)"),
    ]
    text, page = chunk_section(sections[0])[0]
    assert page == 1
    assert text.splitlines() == [
        "COMPUTER SCIENCE > PROGRAMS > Bachelor of Computer Science (Honours Applied Computing)",
        "",
        "Degree Requirements",
        "Total courses: forty.",
        "(a) COMP-1000, COMP-1400, COMP-1410 and two other courses",
        "(b) MATH-1250 (or MATH-1260)",
    ]
    assert "Algorithm design" not in chunk_section(sections[1])[0][0]


def test_a_prerequisite_note_stops_where_the_next_requisite_starts():
    r = parse_requisites("Relational database systems. (Prerequisite: COMP-2547, Antirequisite: COMP-3150) (3 lecture hours)")
    assert r["prerequisites"] == "COMP-2547"
    assert r["prerequisite_codes"] == ["COMP-2547"]            # the antirequisite is not a prerequisite
    assert r["antirequisite_codes"] == ["COMP-3150"]


def test_a_bare_number_borrows_the_subject_of_the_code_before_it():
    r = parse_requisites("(Prerequisites: COMP-1000 and 2087, Prerequisite or Co-requisite: COMP-2087)")
    assert r["prerequisite_codes"] == ["COMP-1000", "COMP-2087"]
