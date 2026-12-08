"""Tests for the parts of the RAG layer that need neither the index nor the API."""
from langchain_core.documents import Document

from coursegraph import rag


def test_extract_codes_normalises_the_ways_students_type_them():
    assert rag.extract_codes("Can I take comp 3150 without COMP-2650 or Comp2540?") == [
        "COMP-3150", "COMP-2650", "COMP-2540",
    ]
    assert rag.extract_codes("What electives are good for AI?") == []


def test_context_is_numbered_and_cited():
    docs = [
        Document(
            page_content="COMP-3150. Database Management Systems\n...",
            metadata={"title": "COMP-3150 Database Management Systems",
                      "source": "Undergraduate Calendar, Winter 2027", "page": 597},
        )
    ]
    context = rag.format_context(docs)
    assert context.startswith("[1] COMP-3150 Database Management Systems (Undergraduate Calendar, Winter 2027, p. 597)")


def test_named_courses_come_first_and_followups_inherit_them(monkeypatch):
    def doc(doc_id, **extra):
        return Document(page_content=doc_id, metadata={"id": doc_id, **extra})

    by_code = {"COMP-3150": doc("COMP-3150", type="course", code="COMP-3150")}

    scored = [(doc("COMP-3150", title="COMP-3150 Database Management Systems"), 0.9),
              (doc("section-0001", title="PROGRAMS"), 0.5),
              (doc("section-0002", title="ACADEMIC REGULATIONS"), 0.4)]

    monkeypatch.setattr(rag, "_lexicon", lambda: ({}, {}))
    monkeypatch.setattr(rag, "_courses_by_code", lambda: by_code)
    monkeypatch.setattr(rag, "_semantic_scores", lambda question: scored)

    ids = [d.metadata["id"] for d in rag.retrieve("Can I take COMP 3150 in second year?", k=2)]
    assert ids == ["COMP-3150", "section-0001"]          # named course first, no duplicate



def test_follow_up_takes_its_courses_from_the_previous_exchange(monkeypatch):
    def doc(doc_id):
        return Document(page_content=doc_id, metadata={"id": doc_id, "title": doc_id})

    by_code = {code: doc(code) for code in ("COMP-3710", "COMP-4730", "COMP-4740")}
    searched = []

    def scores(query):
        searched.append(query)
        return [(doc("section-0001"), 0.5), (doc("section-0002"), 0.4)]

    monkeypatch.setattr(rag, "_lexicon", lambda: ({}, {}))
    monkeypatch.setattr(rag, "_courses_by_code", lambda: by_code)
    monkeypatch.setattr(rag, "_semantic_scores", scores)
    history = [{"role": "user", "content": "What do I need for the AI specialization?"},
               {"role": "assistant", "content": "COMP-3710 [2], and two of COMP-4730 or COMP-4740 [2]."}]

    ids = [d.metadata["id"] for d in rag.retrieve("What are the prerequisites for those courses?", k=4, history=history)]
    assert ids == ["COMP-3710", "COMP-4730", "section-0001", "section-0002"]   # half the slots, in answer order
    assert searched[-1].startswith("What do I need for the AI specialization?")

    # A new topic does not point back, so nothing is carried over.
    ids = [d.metadata["id"] for d in rag.retrieve("What average do I need to stay in co-op?", k=4, history=history)]
    assert ids == ["section-0001", "section-0002"]
    assert searched[-1] == "What average do I need to stay in co-op?"


def test_old_citation_numbers_are_removed_from_history():
    history = [{"role": "user", "content": "Tell me about COMP-3150 [sic]"},
               {"role": "assistant", "content": "It needs COMP-2540 [1] and COMP-2560 [2, 3]."}]
    messages = rag.rag_messages("And after that?", [], history)
    assert messages[1].content == "Tell me about COMP-3150 [sic]"
    assert messages[2].content == "It needs COMP-2540 and COMP-2560."


def test_title_match_outranks_a_slightly_more_similar_variant(monkeypatch):
    def doc(doc_id, title):
        return Document(page_content=doc_id, metadata={"id": doc_id, "title": title})

    scored = [(doc("variant", "Bachelor of Computer Science (Honours) for University Graduates"), 0.73),
              (doc("exact", "Bachelor of Computer Science (Honours)"), 0.68)]
    monkeypatch.setattr(rag, "_lexicon", lambda: ({}, {}))
    monkeypatch.setattr(rag, "_courses_by_code", lambda: {})
    monkeypatch.setattr(rag, "_semantic_scores", lambda question: scored)

    question = "How many courses do I need for the Bachelor of Computer Science Honours degree?"
    assert [d.metadata["id"] for d in rag.retrieve(question, k=1)] == ["exact"]


def test_title_overlap_needs_two_matching_words():
    assert rag.title_overlap("What programs are there?", "PROGRAMS") == 0.0
    assert rag.title_overlap("honours applied computing second year",
                             "Bachelor of Computer Science (Honours Applied Computing)") == 0.5


def fake_lexicon(texts: dict[str, str]):
    words = {doc_id: rag._words(text) for doc_id, text in texts.items()}
    return words, {word: 1.0 for chunk in words.values() for word in chunk}


def test_a_chunk_containing_the_questions_rare_words_outranks_a_more_similar_one(monkeypatch):
    def doc(doc_id):
        return Document(page_content=doc_id, metadata={"id": doc_id, "title": doc_id})

    texts = {"ai-topics": "advanced topics in artificial intelligence",
             "ai-concepts": "search, logic, machine learning and planning"}
    monkeypatch.setattr(rag, "_courses_by_code", lambda: {})
    monkeypatch.setattr(rag, "_lexicon", lambda: fake_lexicon(texts))
    monkeypatch.setattr(rag, "_semantic_scores", lambda q: [(doc("ai-topics"), 0.55), (doc("ai-concepts"), 0.45)])

    ids = [d.metadata["id"] for d in rag.retrieve("Which courses cover machine learning?", k=1)]
    assert ids == ["ai-concepts"]


def test_near_identical_chunks_are_limited_to_two(monkeypatch):
    def doc(doc_id):
        return Document(page_content=doc_id, metadata={"id": doc_id, "title": doc_id})

    same = ("supervised experience in an approved career related setting with a focus on the application of "
            "theory and the development of transferable skills, offered on a pass or non-pass basis")
    texts = {f"work-term-{n}": f"{same} term {n}" for n in (1, 2, 3, 4)}
    texts["co-op-rules"] = "students must complete at least three paid work experiences"
    monkeypatch.setattr(rag, "_courses_by_code", lambda: {})
    monkeypatch.setattr(rag, "_lexicon", lambda: fake_lexicon(texts))
    scored = [(doc(f"work-term-{n}"), 0.9 - n / 100) for n in (1, 2, 3, 4)] + [(doc("co-op-rules"), 0.5)]
    monkeypatch.setattr(rag, "_semantic_scores", lambda q: scored)

    ids = [d.metadata["id"] for d in rag.retrieve("zzz", k=3)]
    assert ids == ["work-term-1", "work-term-2", "co-op-rules"]


def test_a_course_can_be_named_by_its_number_alone(monkeypatch):
    def doc(code):
        return Document(page_content=code, metadata={"id": code, "title": code})

    known = {code: doc(code) for code in ("COMP-4540", "COMP-2540", "MATH-1730", "STAT-2910")}
    monkeypatch.setattr(rag, "_courses_by_code", lambda: known)
    monkeypatch.setattr(rag, "_subjects", lambda: frozenset({"COMP", "MATH", "STAT", "HIST"}))

    assert rag.named_courses("what are the prereqs for 4540") == ["COMP-4540"]
    assert rag.named_courses("Should I take 4540 before comp 2540 or COMP-2540?") == ["COMP-4540", "COMP-2540"]
    assert rag.named_courses("Is 1730 hard?") == ["MATH-1730"]                 # the only course numbered 1730
    assert rag.named_courses("Which courses run in Winter 2027?") == []        # a year, not a course
    assert rag.named_courses("What about HIST-2540 or COMP-9999?") == []       # real subjects, no such course here
    assert rag.named_courses("I moved here from 2540 King Street") == ["COMP-2540"]   # known limit: any 4-digit match


def test_gemma_gets_its_instructions_in_the_first_user_turn():
    from coursegraph import llm

    messages = llm.to_messages("Answer from the sources.", [{"role": "user", "content": "Hi"},
                                                            {"role": "assistant", "content": "Hello"}], "Next?")
    merged = llm._for_model("google/gemma-3-12b-it", messages)
    assert [m.type for m in merged] == ["human", "ai", "human"]
    assert merged[0].content == "Answer from the sources.\n\nHi"
    assert llm._for_model("api-model", messages) == messages        # other models are left alone


def test_streamed_nvidia_events_are_read_into_text():
    from coursegraph import llm

    lines = [b'data: {"choices":[{"delta":{"role":"assistant"}}]}', b"",
             b'data: {"choices":[{"delta":{"content":"COMP-2120 needs "}}]}',
             b'data: {"choices":[{"delta":{"content":"COMP-1410."}}]}', b"data: [DONE]",
             b'data: {"choices":[{"delta":{"content":"ignored"}}]}']
    assert "".join(llm.stream_events(lines)) == "COMP-2120 needs COMP-1410."
