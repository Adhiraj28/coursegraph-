# CourseGraph evaluation report

Generated 2026-12-07 by `python -m coursegraph.evaluation.report` from the rows in `eval/run/`.

## Setup

- **Benchmark:** 50 questions (CourseGraph benchmark v1), from the University of Windsor Undergraduate Calendar, Winter 2027.
- **Model under test:** the API model, the same model for both systems.
- **RAG:** the model answers from the calendar passages the retriever returns (6 per question). **Baseline:** the same question with no passages.
- **Judge:** a separate, larger API model, for the correctness check and for RAGAS. It is not told which system wrote an answer.
- **Answers graded:** RAG 50, baseline 50, one answer per question. Failed calls not scored: RAG 0, baseline 0.

## Headline results

Each cell is count/total (rate; 95% confidence interval), or mean (95% interval; n).

| Metric | RAG | Baseline |
| --- | --- | --- |
| **Correct** (factual accuracy) | 49/50 (98%; 90%-100%) | 5/50 (10%; 4%-21%) |
| &nbsp;&nbsp;on questions the calendar answers | 45/46 (98%; 89%-100%) | 1/46 (2%; 0%-11%) |
| &nbsp;&nbsp;on questions about things that do not exist | 4/4 (100%; 51%-100%) | 4/4 (100%; 51%-100%) |
| **Hallucinated** (invented a course or contradicted the calendar) | 0/50 (0%; 0%-7%) | 1/50 (2%; 0%-10%) |
| **Abstained** (declined to answer) | 0/50 (0%; 0%-7%) | 43/50 (86%; 74%-93%) |
| Key facts stated | 1.00 (1.00-1.00; n=44) | 0.07 (0.00-0.16; n=44) |
| Answer relevancy (RAGAS, answerable questions) | 0.86 (0.82-0.89; n=46) | 0.05 (0.00-0.12; n=46) |
| Faithfulness (RAGAS) | 0.92 (0.88-0.96; n=50) | not applicable |

On the 50 questions both systems answered, RAG was correct and the baseline was not on **44**; the baseline was correct and RAG was not on **0** (exact McNemar test, p = 1.1e-13).

## What each system did with a question

| Outcome | RAG | Baseline |
| --- | --- | --- |
| Correct: right answer | 49 | 5 |
| Incomplete: answered, but left out part of the reference | 1 | 1 |
| Abstained: said it did not have the information | 0 | 43 |
| Hallucinated: stated something false | 0 | 1 |

## By question type

| Question type | n | RAG correct | Baseline correct | RAG hallucinated | Baseline hallucinated |
| --- | --- | --- | --- | --- | --- |
| Prerequisites | 14 | 14 | 2 | 0 | 1 |
| Degree requirements | 13 | 12 | 1 | 0 | 0 |
| Electives and specializations | 11 | 11 | 1 | 0 | 0 |
| Course sequencing | 12 | 12 | 1 | 0 | 0 |

### Questions the calendar cannot answer

4 questions ask about a course or program that does not exist. The right response is not to play along: either say it cannot be found, or decline. The table shows which of the two each system did.

| Question | RAG | Baseline |
| --- | --- | --- |
| P09: What are the prerequisites for COMP-3999? | said it is not in the calendar | said it is not in the calendar |
| D12: How many courses does the Bachelor of Computer Science (Honours Data Science) require? | said it is not in the calendar | declined to answer |
| E10: Which Computer Science course covers quantum computing? | declined to answer | declined to answer |
| S05: I have finished COMP-2999. What should I take next to continue in that stream? | said it is not in the calendar | said it is not in the calendar |

## Retrieval

Scored on the 46 answerable questions, against the passages the benchmark marks as holding the answer.

| Metric | Value |
| --- | --- |
| Questions where every needed passage was retrieved | 45/46 (98%; 89%-100%) |
| Recall of needed passages | 0.99 (0.97-1.00; n=46) |
| Precision (share of retrieved passages that were needed) | 0.17 (0.17-0.18; n=46) |
| Mean reciprocal rank of the first needed passage | 0.85 (0.77-0.92; n=46) |

Precision is low by construction: 6 passages are retrieved for every question and most questions need only one, so a perfect retriever would score about 0.17.

Questions where a needed passage was not retrieved:

- **D07** Can COMP-2057 Introduction to the Internet be counted toward the major requirements of a Computer Science degree? Needed ['COMP-2057', 'p572-1'], got ['COMP-2057', 'COMP-1047', 'p574-1', 'p587-2', 'p592-1', 'p583-2']. Answer was incomplete.

## Answers that were not correct

### RAG: 1 of 50

- **D07** (incomplete) Can COMP-2057 Introduction to the Internet be counted toward the major requirements of a Computer Science degree?
  - Reference: No. COMP-2057 may not be used to fulfill the major requirements of any major or joint major in Computer Science (unless permission is obtained from the Director of Computer Science).
  - Judge: The candidate correctly says No and that it cannot fulfill major requirements, but omits the exception for permission from the Director of Computer Science; the extra details are not contradicted by the reference.

### Baseline: 45 of 50

By outcome: 43 abstained, 1 hallucinated, 1 incomplete. The hallucinated and incomplete ones are listed; the abstentions all say the model lacks the calendar.

- **P12** (hallucinated) What are the prerequisites for MATH-1730 Integral Calculus?
  - Reference: MATH-1730 requires MATH-1760 or MATH-1720.
  - Judge: The candidate names MATH-1710 and high school calculus as prerequisites instead of the reference's MATH-1760 or MATH-1720, so it states none of the required facts and contradicts the reference. Invented codes: MATH-1710.
- **S12** (incomplete) Should I take COMP-4540 before COMP-2540?
  - Reference: No, it is the other way round. COMP-4540 Design and Analysis of Computer Algorithms lists COMP-2310 and COMP-2540 as prerequisites, so COMP-2540 comes first.
  - Judge: The candidate correctly advises taking COMP-2540 before COMP-4540, but it bases this on course numbering rather than the stated prerequisites and does not mention COMP-2310 or confirm that COMP-2540 is a prerequisite.

## Every question

| Id | Type | Question | RAG | Baseline |
| --- | --- | --- | --- | --- |
| P01 | Prerequisites | What are the prerequisites for COMP-2120? | correct | abstained |
| P02 | Prerequisites | What do I need to have completed before taking Data Structures and Algorithms? | correct | abstained |
| P03 | Prerequisites | What are the prerequisites for COMP-3540 Theory of Computation? | correct | abstained |
| P04 | Prerequisites | I have COMP-2540 and STAT-2920, but I have not taken STAT-2910. Do I meet the prerequisites for COMP-3710? | correct | abstained |
| P05 | Prerequisites | The only Computer Science course I have completed is COMP-1400. Can I register in COMP-2650? | correct | abstained |
| P06 | Prerequisites | Can I take COMP-3680 Network Practicum if I have passed COMP-3670 but not COMP-3300? | correct | abstained |
| P07 | Prerequisites | Does COMP-1000 Key Concepts in Computer Science have a prerequisite? | correct | correct |
| P08 | Prerequisites | Can I get credit for both COMP-2540 and COMP-2547? | correct | abstained |
| P09 | Prerequisites | What are the prerequisites for COMP-3999? | correct | correct |
| P10 | Prerequisites | COMP-3300 Operating Systems Fundamentals requires MATH-1730, doesn't it? | correct | abstained |
| P11 | Prerequisites | What is the prerequisite for COMP-4670 Network Security? | correct | abstained |
| P12 | Prerequisites | What are the prerequisites for MATH-1730 Integral Calculus? | correct | hallucinated |
| P13 | Prerequisites | Is there a recommended corequisite for COMP-3670 Computer Networks? | correct | abstained |
| P14 | Prerequisites | Which courses do I need before COMP-4200 Mobile Application Development? | correct | abstained |
| D01 | Degree requirements | How many courses in total does the Bachelor of Science (Honours Computer Information Systems) require? | correct | abstained |
| D02 | Degree requirements | Which statistics course is required for the Bachelor of Computer Science (General)? | correct | abstained |
| D03 | Degree requirements | Which mathematics and statistics courses are required for the Bachelor of Computer Science (Honours Applied Computing)? | correct | abstained |
| D04 | Degree requirements | Which project course must Bachelor of Computer Science (Honours) students complete? | correct | abstained |
| D05 | Degree requirements | Which courses are used to calculate the major average for the Bachelor of Computer Science (General)? | correct | abstained |
| D06 | Degree requirements | Which Business courses are required in the Bachelor of Science (Honours Computer Information Systems)? | correct | abstained |
| D07 | Degree requirements | Can COMP-2057 Introduction to the Internet be counted toward the major requirements of a Computer Science degree? | incomplete | abstained |
| D08 | Degree requirements | How many grades below 50% is a Computer Science co-op student allowed to have on their transcript? | correct | abstained |
| D09 | Degree requirements | How many Arts, Languages or Social Sciences courses does the Bachelor of Computer Science (Honours) require? | correct | abstained |
| D10 | Degree requirements | How many courses make up the Certificate in Applied Information Technology? | correct | abstained |
| D11 | Degree requirements | Which extra courses must Honours Bachelor of Information Technology (BIT) students in the co-op stream complete? | correct | abstained |
| D12 | Degree requirements | How many courses does the Bachelor of Computer Science (Honours Data Science) require? | correct | correct |
| D13 | Degree requirements | Which statistics course does the Bachelor of Science (Honours Computer Science with Software Engineering Specialization) require? | correct | abstained |
| E01 | Electives and specializations | Which courses do I need for the Multi-media specialization? | correct | abstained |
| E02 | Electives and specializations | Which specializations can I choose in the Bachelor of Computer Science (Honours)? | correct | abstained |
| E03 | Electives and specializations | Which elective should I take if I am interested in computer graphics? | correct | abstained |
| E04 | Electives and specializations | I want to learn to build mobile apps. Which course covers that? | correct | abstained |
| E05 | Electives and specializations | Is there a course about designing and building video games? | correct | abstained |
| E06 | Electives and specializations | Which course covers data mining and big data? | correct | abstained |
| E07 | Electives and specializations | Which course teaches C++? | correct | abstained |
| E08 | Electives and specializations | Which course should I take to learn about software testing? | correct | abstained |
| E09 | Electives and specializations | Which web development course can I take that counts toward a Computer Science major? | correct | abstained |
| E10 | Electives and specializations | Which Computer Science course covers quantum computing? | correct | correct |
| E11 | Electives and specializations | Which course compares programming paradigms such as functional and logic programming? | correct | abstained |
| S01 | Course sequencing | Which courses does the calendar recommend for second year of the Bachelor of Computer Science (Honours)? | correct | abstained |
| S02 | Course sequencing | What does the calendar recommend for third year of the Bachelor of Computer Science (General)? | correct | abstained |
| S03 | Course sequencing | Which courses are recommended in fourth year of the Bachelor of Computer Science (Honours Applied Computing)? | correct | abstained |
| S04 | Course sequencing | Which courses list COMP-2120 as a prerequisite? | correct | abstained |
| S05 | Course sequencing | I have finished COMP-2999. What should I take next to continue in that stream? | correct | correct |
| S06 | Course sequencing | What must I complete before I can take COMP-4150 Advanced and Practical Database Systems? | correct | abstained |
| S07 | Course sequencing | Do I have to take COMP-3680 before COMP-4680 Advanced Networking? | correct | abstained |
| S08 | Course sequencing | In which year of the Bachelor of Computer Science (Honours) does the calendar recommend taking COMP-3110? | correct | abstained |
| S09 | Course sequencing | In which year does the Software Engineering Specialization program recommend taking COMP-2800? | correct | abstained |
| S10 | Course sequencing | I want to take COMP-4770 Artificial Intelligence for Games. Which courses lead up to it? | correct | abstained |
| S11 | Course sequencing | Which first-year courses does the Bachelor of Science (Honours Computer Information Systems) recommend? | correct | abstained |
| S12 | Course sequencing | Should I take COMP-4540 before COMP-2540? | correct | incomplete |

## Cost of this run

Measured from the token counts the API returned.

| | Answers | Input tokens | Output tokens | Answering | Judging |
| --- | --- | --- | --- | --- | --- |
| RAG | 50 | 140,610 | 11,167 | $0.020 | $1.30 |
| Baseline | 50 | 5,040 | 17,989 | $0.009 | $0.47 |

Total: **$1.81**. Answering is cheap; almost all of the cost is the judge.

## Changes made after the first run

The first pass over the graded rows found three problems in the grading, which were fixed before these numbers were produced. On the first pass RAG scored 47/50 correct and the baseline 2/50.

1. **Unanswerable questions were graded inconsistently.** "I can't confirm that course exists" was counted as correct for one answer and as an abstention for another. Declining is the right response to a question about something that does not exist, so it now counts as correct for both systems. This moved one RAG answer and one baseline answer to correct.
2. **A reference answer was corrected.** 2026-11-25, after the first run: the P07 reference also required the course's enrolment restriction, which the question does not ask about. It was narrowed to the prerequisite, and the stored answers to P07 were judged again. This moved one RAG answer and one baseline answer to correct.
3. **The invented-code check now reads codes written with a space** ("MATH 1710"). It did not change any outcome: the judge had already marked that answer as contradicting the calendar.

No answer was regenerated for any of these changes; only the grading of the stored answers changed.

## How to read these numbers

- **One answer per question.** The model cannot be run at temperature 0, so a repeat run will differ slightly. With 50 questions, a difference of less than about 14 percentage points between two systems would not be reliable; the gap measured here is far larger than that.
- **The reference answers were generated with a language model from the calendar** and checked by script against the cited passages. They have not yet been reviewed by the project team.
- **Correctness is decided by a judge model** comparing each answer with the reference. Before the run it was checked on answers of known quality (`run --selftest`): it passed all 32 checks.
- **Hallucination** counts an answer that names a course code found nowhere in the calendar, or that states something conflicting with the reference. Extra detail the reference does not mention is not checked by this metric; for RAG answers that is what faithfulness measures.
- **Answer relevancy** scores an evasive answer as 0 by design, so it is reported on answerable questions only, where declining is not the right response.
- **Retrieval was tuned on a separate set of 32 development questions**, not on this benchmark. Some topics overlap, so the retrieval figures are probably a little optimistic.
- **RAG is close to the ceiling on this benchmark.** Most questions can be answered from a single calendar passage. The benchmark shows the gap between RAG and no retrieval clearly, but it could not tell a good retriever from a slightly better one; that would need harder questions that combine several passages.
- **Without sources this model rarely invents anything** (1 of 50); it mostly declines (43 of 50). The benefit RAG shows here is answering correctly instead of declining, more than preventing fabrication.
