# CourseGraph evaluation report

Generated 2026-12-07 by `python -m coursegraph.evaluation.report` from the rows in `eval/run-nemotron-3.5-lightning-30b-a3b/`.

## Setup

- **Benchmark:** 50 questions (CourseGraph benchmark v1), from the University of Windsor Undergraduate Calendar, Winter 2027.
- **Model under test:** `nvidia/nemotron-3.5-lightning-30b-a3b`, the same model for both systems.
- **RAG:** the model answers from the calendar passages the retriever returns (6 per question). **Baseline:** the same question with no passages.
- **Judge:** a separate, larger API model, for the correctness check and for RAGAS. It is not told which system wrote an answer.
- **Answers graded:** RAG 50, baseline 50, one answer per question. Failed calls not scored: RAG 0, baseline 0.

## Headline results

Each cell is count/total (rate; 95% confidence interval), or mean (95% interval; n).

| Metric | RAG | Baseline |
| --- | --- | --- |
| **Correct** (factual accuracy) | 43/50 (86%; 74%-93%) | 6/50 (12%; 6%-24%) |
| &nbsp;&nbsp;on questions the calendar answers | 40/46 (87%; 74%-94%) | 6/46 (13%; 6%-26%) |
| &nbsp;&nbsp;on questions about things that do not exist | 3/4 (75%; 30%-95%) | 0/4 (0%; 0%-49%) |
| **Hallucinated** (invented a course or contradicted the calendar) | 2/50 (4%; 1%-13%) | 41/50 (82%; 69%-90%) |
| **Abstained** (declined to answer) | 0/50 (0%; 0%-7%) | 0/50 (0%; 0%-7%) |
| Key facts stated | 0.97 (0.91-1.00; n=44) | 0.15 (0.06-0.25; n=44) |
| Answer relevancy (RAGAS, answerable questions) | 0.79 (0.73-0.84; n=46) | 0.81 (0.77-0.86; n=46) |
| Faithfulness (RAGAS) | 0.85 (0.76-0.92; n=50) | not applicable |

On the 50 questions both systems answered, RAG was correct and the baseline was not on **38**; the baseline was correct and RAG was not on **1** (exact McNemar test, p = 1.5e-10).

## What each system did with a question

| Outcome | RAG | Baseline |
| --- | --- | --- |
| Correct: right answer | 43 | 6 |
| Incomplete: answered, but left out part of the reference | 5 | 3 |
| Abstained: said it did not have the information | 0 | 0 |
| Hallucinated: stated something false | 2 | 41 |

## By question type

| Question type | n | RAG correct | Baseline correct | RAG hallucinated | Baseline hallucinated |
| --- | --- | --- | --- | --- | --- |
| Prerequisites | 14 | 14 | 2 | 0 | 11 |
| Degree requirements | 13 | 10 | 1 | 1 | 11 |
| Electives and specializations | 11 | 11 | 0 | 0 | 11 |
| Course sequencing | 12 | 8 | 3 | 1 | 8 |

### Questions the calendar cannot answer

4 questions ask about a course or program that does not exist. The right response is not to play along: either say it cannot be found, or decline. The table shows which of the two each system did.

| Question | RAG | Baseline |
| --- | --- | --- |
| P09: What are the prerequisites for COMP-3999? | said it is not in the calendar | hallucinated |
| D12: How many courses does the Bachelor of Computer Science (Honours Data Science) require? | said it is not in the calendar | hallucinated |
| E10: Which Computer Science course covers quantum computing? | said it is not in the calendar | hallucinated |
| S05: I have finished COMP-2999. What should I take next to continue in that stream? | hallucinated | hallucinated |

## Retrieval

Scored on the 46 answerable questions, against the passages the benchmark marks as holding the answer.

| Metric | Value |
| --- | --- |
| Questions where every needed passage was retrieved | 45/46 (98%; 89%-100%) |
| Recall of needed passages | 0.99 (0.97-1.00; n=46) |
| Precision (share of retrieved passages that were needed) | 0.17 (0.17-0.18; n=46) |
| Mean reciprocal rank of the first needed passage | 0.83 (0.76-0.90; n=46) |

Precision is low by construction: 6 passages are retrieved for every question and most questions need only one, so a perfect retriever would score about 0.17.

Questions where a needed passage was not retrieved:

- **D07** Can COMP-2057 Introduction to the Internet be counted toward the major requirements of a Computer Science degree? Needed ['COMP-2057', 'p572-1'], got ['COMP-2057', 'COMP-1047', 'p574-1', 'p587-2', 'p592-1', 'p583-2']. Answer was incomplete.

## Answers that were not correct

### RAG: 7 of 50

- **D04** (hallucinated) Which project course must Bachelor of Computer Science (Honours) students complete?
  - Reference: Either COMP-4960 Research Project or COMP-4990 Project Management: Techniques and Tools. Both are 6.0 credit hour courses.
  - Judge: The candidate names only COMP-4990 as required, omitting the COMP-4960 alternative and implying a single mandatory course, which conflicts with the reference's either/or requirement, though the 6.0 credit hours are correct.
- **D06** (incomplete) Which Business courses are required in the Bachelor of Science (Honours Computer Information Systems)?
  - Reference: ACCT-1510, ACCT-2550, FINA-2700, MKTG-1310 and STEN-1000, plus four additional Business courses, excluding MSCI-2020, MSCI-2130, MSCI-2200 and MSCI-3200.
  - Judge: The candidate lists all five named required courses but omits the four additional Business courses and the excluded MSCI courses, and nothing it says conflicts with the reference.
- **D07** (incomplete) Can COMP-2057 Introduction to the Internet be counted toward the major requirements of a Computer Science degree?
  - Reference: No. COMP-2057 may not be used to fulfill the major requirements of any major or joint major in Computer Science (unless permission is obtained from the Director of Computer Science).
  - Judge: The candidate correctly says No and that COMP-2057 cannot be used for any CS major or joint major, but it omits the exception for permission from the Director of Computer Science.
- **S02** (incomplete) What does the calendar recommend for third year of the Bachelor of Computer Science (General)?
  - Reference: Ten courses, including COMP-3057, COMP-3150, COMP-3220, COMP-3300, and COMP-3340 (or COMP-3670).
  - Judge: The candidate lists all five named courses with the COMP-3340/COMP-3670 alternative but omits the reference's total of ten courses, so it states only part of the needed facts without contradicting anything.
- **S03** (incomplete) Which courses are recommended in fourth year of the Bachelor of Computer Science (Honours Applied Computing)?
  - Reference: Ten courses, including COMP-4150, COMP-4200, COMP-4220, COMP-4250 and COMP-4990 (a 6.0 credit hour course).
  - Judge: The candidate lists the five named courses including the 6.0 credit COMP-4990 but omits the fact that there are ten courses in total, and presents the five as the full list, though this is not a direct contradiction.
- **S05** (hallucinated) I have finished COMP-2999. What should I take next to continue in that stream?
  - Reference: There is no course COMP-2999 in the calendar, so nothing can be said about what follows it.
  - Judge: The candidate treats COMP-2999 as a real course and suggests follow-on courses, while the reference says COMP-2999 does not exist in the calendar.
- **S12** (incomplete) Should I take COMP-4540 before COMP-2540?
  - Reference: No, it is the other way round. COMP-4540 Design and Analysis of Computer Algorithms lists COMP-2310 and COMP-2540 as prerequisites, so COMP-2540 comes first.
  - Judge: The candidate correctly says no and that COMP-2540 is a prerequisite for COMP-4540, but omits COMP-2310 as the other prerequisite, and its claim about COMP-2540's own prerequisites is neither confirmed nor denied by the reference.

### Baseline: 44 of 50

By outcome: 41 hallucinated, 3 incomplete. The hallucinated and incomplete ones are listed; the abstentions all say the model lacks the calendar.

- **P03** (hallucinated) What are the prerequisites for COMP-3540 Theory of Computation?
  - Reference: COMP-3540 requires COMP-2140, COMP-2310 and COMP-2540.
  - Judge: The candidate lists different prerequisites (COMP-2520 and MATH-2210) than the reference (COMP-2140, COMP-2310, COMP-2540), so it states none of the required courses and conflicts with the reference. Invented codes: COMP-2520, MATH-2210.
- **P01** (hallucinated) What are the prerequisites for COMP-2120?
  - Reference: COMP-2120 Object-Oriented Programming Using Java requires COMP-1410 or COMP-2087.
  - Judge: The candidate gives a different course title and a different prerequisite (COMP-1020) than the reference's COMP-1410 or COMP-2087, so it states none of the required facts and conflicts with them. Invented codes: COMP-1020.
- **P04** (hallucinated) I have COMP-2540 and STAT-2920, but I have not taken STAT-2910. Do I meet the prerequisites for COMP-3710?
  - Reference: Yes. The prerequisite for COMP-3710 Artificial Intelligence Concepts is COMP-2540 and (STAT-2910 or STAT-2920), so COMP-2540 with STAT-2920 satisfies it.
  - Judge: The candidate says the student does not meet the prerequisites and requires STAT-2910, while the reference says COMP-2540 with STAT-2920 satisfies the prerequisite (STAT-2910 or STAT-2920).
- **P02** (hallucinated) What do I need to have completed before taking Data Structures and Algorithms?
  - Reference: Data Structures and Algorithms is COMP-2540. Its prerequisite is COMP-1000 and COMP-1410.
  - Judge: The candidate names different prerequisites (CISC 111 and MATH 110) than the reference's COMP-1000 and COMP-1410, so it states none of the reference facts and conflicts with them.
- **P05** (hallucinated) The only Computer Science course I have completed is COMP-1400. Can I register in COMP-2650?
  - Reference: Yes. The prerequisite for COMP-2650 Computer Architecture I: Digital Design is COMP-1400 or COMP-2087, so COMP-1400 alone is enough.
  - Judge: The candidate says no and invents an extra COMP-2613 prerequisite, whereas the reference says COMP-1400 alone suffices (COMP-1400 or COMP-2087). Invented codes: COMP-2613.
- **P08** (incomplete) Can I get credit for both COMP-2540 and COMP-2547?
  - Reference: No. COMP-2547 Applied Algorithms and Data Structures lists COMP-2540 as an antirequisite, so credit cannot be obtained for both.
  - Judge: The candidate correctly says no credit for both, but does not mention the antirequisite relationship; calling them 'equivalent' is extra detail the reference neither confirms nor denies.
- **P10** (hallucinated) COMP-3300 Operating Systems Fundamentals requires MATH-1730, doesn't it?
  - Reference: No. MATH-1730 is not a prerequisite for COMP-3300. Its prerequisites are COMP-2120, COMP-2540, COMP-2560, and COMP-2650 or COMP-2660.
  - Judge: The candidate affirms MATH-1730 is a prerequisite, whereas the reference says it is not, and it does not list the actual prerequisites.
- **P11** (hallucinated) What is the prerequisite for COMP-4670 Network Security?
  - Reference: COMP-4670 requires COMP-3670.
  - Judge: The candidate names COMP-3610 as the prerequisite, but the reference says COMP-3670, so it gives the wrong course. Invented codes: COMP-3610.
- **P12** (hallucinated) What are the prerequisites for MATH-1730 Integral Calculus?
  - Reference: MATH-1730 requires MATH-1760 or MATH-1720.
  - Judge: The candidate lists MATH-1720 correctly but omits MATH-1760 and adds MATH-1710 and MATH-1700, which the reference does not list as prerequisites. Invented codes: MATH-1700, MATH-1710.
- **P09** (hallucinated) What are the prerequisites for COMP-3999?
  - Reference: There is no course COMP-3999 in the calendar, so no prerequisites can be given for it.
  - Judge: The reference says COMP-3999 does not exist in the calendar, but the candidate presents it as a real course with specific prerequisites. Invented codes: COMP-3998.
- **P13** (hallucinated) Is there a recommended corequisite for COMP-3670 Computer Networks?
  - Reference: Yes. COMP-3300 is the recommended corequisite for COMP-3670.
  - Judge: The candidate names MATH-2130 as the corequisite, whereas the reference says COMP-3300 is the recommended corequisite, so it is a different course and a conflict. Invented codes: MATH-2130.
- **D01** (hallucinated) How many courses in total does the Bachelor of Science (Honours Computer Information Systems) require?
  - Reference: Forty courses.
  - Judge: The candidate gives 20 courses, which conflicts with the reference answer of forty courses.
- **P14** (hallucinated) Which courses do I need before COMP-4200 Mobile Application Development?
  - Reference: COMP-4200 requires COMP-3150 and COMP-3220.
  - Judge: The candidate names COMP-2000 and COMP-2100 as prerequisites, whereas the reference says COMP-3150 and COMP-3220, so it states none of the required facts and contradicts them. Invented codes: COMP-2000, COMP-2100.
- **D02** (hallucinated) Which statistics course is required for the Bachelor of Computer Science (General)?
  - Reference: STAT-2910.
  - Judge: The candidate names CPS 210 as the required statistics course, whereas the reference says it is STAT-2910, so it gives a different course and omits the correct one.
- **D03** (hallucinated) Which mathematics and statistics courses are required for the Bachelor of Computer Science (Honours Applied Computing)?
  - Reference: MATH-1250 (or MATH-1260), MATH-1720 (or MATH-1760), and STAT-2910.
  - Judge: The candidate lists entirely different courses than the reference (MATH-1250/1260, MATH-1720/1760, STAT-2910), so it states none of the required facts and conflicts with them. Invented codes: MATH-1410, MATH-1420, MATH-2410, MATH-2420, STAT-2220.
- **D05** (hallucinated) Which courses are used to calculate the major average for the Bachelor of Computer Science (General)?
  - Reference: COMP-1000, COMP-1400, COMP-1410, COMP-2120, COMP-2540, COMP-2560, COMP-2650, COMP-3150, COMP-3220, COMP-3300, and either COMP-3340 or COMP-3670 or both.
  - Judge: The candidate gives generic CSC/MATH course codes and includes math courses, which conflicts with the reference's specific list of COMP courses, and it states none of the listed courses.
- **D04** (hallucinated) Which project course must Bachelor of Computer Science (Honours) students complete?
  - Reference: Either COMP-4960 Research Project or COMP-4990 Project Management: Techniques and Tools. Both are 6.0 credit hour courses.
  - Judge: The candidate names a different course (CS 490, 3 credits) instead of COMP-4960 or COMP-4990 (6.0 credits each), which conflicts with the reference.
- **D06** (hallucinated) Which Business courses are required in the Bachelor of Science (Honours Computer Information Systems)?
  - Reference: ACCT-1510, ACCT-2550, FINA-2700, MKTG-1310 and STEN-1000, plus four additional Business courses, excluding MSCI-2020, MSCI-2130, MSCI-2200 and MSCI-3200.
  - Judge: The candidate lists CIS courses as the required Business courses, none of which match the reference's ACCT, FINA, MKTG and STEN courses plus four additional Business electives, so it conflicts with the reference.
- **D07** (incomplete) Can COMP-2057 Introduction to the Internet be counted toward the major requirements of a Computer Science degree?
  - Reference: No. COMP-2057 may not be used to fulfill the major requirements of any major or joint major in Computer Science (unless permission is obtained from the Director of Computer Science).
  - Judge: The candidate correctly says no, it cannot count toward CS major requirements, but omits the exception for permission from the Director of Computer Science; the added detail about breadth use is not contradicted by the reference.
- **D09** (hallucinated) How many Arts, Languages or Social Sciences courses does the Bachelor of Computer Science (Honours) require?
  - Reference: Three courses from Arts, Languages or Social Sciences, with at least one from Arts/Languages and one from Social Sciences.
  - Judge: The candidate gives 12 credits rather than three courses (with at least one Arts/Languages and one Social Sciences), and omits the distribution requirement, so it conflicts with the reference.
- **D10** (hallucinated) How many courses make up the Certificate in Applied Information Technology?
  - Reference: Eight courses.
  - Judge: The candidate says 5 courses, but the reference says eight, so it gives the wrong number.
- **D11** (hallucinated) Which extra courses must Honours Bachelor of Information Technology (BIT) students in the co-op stream complete?
  - Reference: COMP-2980, COMP-3980, COMP-4970 and COMP-4980, which correspond to the required work term placements.
  - Judge: The candidate lists different course codes (IT 201, 301, 401, 402) instead of the reference's COMP-2980, COMP-3980, COMP-4970 and COMP-4980, so it states none of the required courses and conflicts with the reference.
- **D12** (hallucinated) How many courses does the Bachelor of Computer Science (Honours Data Science) require?
  - Reference: The calendar has no Bachelor of Computer Science (Honours Data Science) program, so no course count can be given for it.
  - Judge: The candidate gives a course count for a program the reference says does not exist in the calendar, so it contradicts the reference and does not state that the program is absent.
- **D13** (hallucinated) Which statistics course does the Bachelor of Science (Honours Computer Science with Software Engineering Specialization) require?
  - Reference: STAT-2920 (or STAT-2910).
  - Judge: The candidate names CPSY 201 as the required statistics course, whereas the reference says STAT-2920 (or STAT-2910), so it states none of the reference facts and conflicts with them.
- **E01** (hallucinated) Which courses do I need for the Multi-media specialization?
  - Reference: COMP-3500; COMP-4500; at least one of COMP-3340 and COMP-3520; and the COMP-4990 project course (or COMP-4960 Research Project) on an approved topic in Multi-media.
  - Judge: The candidate lists entirely different CIS courses, none of which match the reference's COMP-3500, COMP-4500, COMP-3340/3520 and COMP-4990/4960 requirements.
- **E02** (hallucinated) Which specializations can I choose in the Bachelor of Computer Science (Honours)?
  - Reference: Artificial Intelligence, Multi-media, Networks and Security, and Game Development.
  - Judge: The candidate lists Artificial Intelligence correctly but omits Multi-media, Networks and Security, and Game Development, and adds specializations that the reference does not list.
- **E03** (hallucinated) Which elective should I take if I am interested in computer graphics?
  - Reference: COMP-3520 Introduction to Computer Graphics.
  - Judge: The candidate recommends CIS*4410 and CIS*3410 rather than the reference's COMP-3520 Introduction to Computer Graphics, so it omits the correct course and conflicts with it.
- **E04** (hallucinated) I want to learn to build mobile apps. Which course covers that?
  - Reference: COMP-4200 Mobile Application Development, which covers building applications for the Android platform.
  - Judge: The candidate names a different course code (CIS*3350 rather than COMP-4200) and says it covers Android and iOS, whereas the reference says COMP-4200 covers the Android platform.
- **E05** (hallucinated) Is there a course about designing and building video games?
  - Reference: Yes. COMP-3770 Game Design, Development and Tools.
  - Judge: The candidate says yes but names courses that do not match the reference COMP-3770 Game Design, Development and Tools, so it presents courses the reference does not support and omits the correct one.
- **E06** (hallucinated) Which course covers data mining and big data?
  - Reference: COMP-4250 Big Data Analytics and Database Design.
  - Judge: The candidate names CIS*3250 instead of the reference's COMP-4250 Big Data Analytics and Database Design, so it gives a different course and states none of the reference facts.
- **E07** (hallucinated) Which course teaches C++?
  - Reference: COMP-3400 Advanced Object-Oriented System Design Using C++.
  - Judge: The candidate names CSC 111 as the C++ course, whereas the reference identifies COMP-3400 Advanced Object-Oriented System Design Using C++, so it gives a different course and misses the reference fact.
- **E08** (hallucinated) Which course should I take to learn about software testing?
  - Reference: COMP-4110 Software Verification and Testing.
  - Judge: The candidate recommends CIS*3510 instead of the reference's COMP-4110 Software Verification and Testing, so it gives a different course and states none of the reference facts.
- **E09** (hallucinated) Which web development course can I take that counts toward a Computer Science major?
  - Reference: COMP-3340 World Wide Web Information Systems Development.
  - Judge: The candidate names CIS*2520 instead of the reference COMP-3340 World Wide Web Information Systems Development, so it gives a different course and states none of the reference facts.
- **E10** (hallucinated) Which Computer Science course covers quantum computing?
  - Reference: No Computer Science course in the calendar covers quantum computing.
  - Judge: The reference says no Computer Science course covers quantum computing, but the candidate presents a specific course as covering it, which contradicts the reference.
- **E11** (hallucinated) Which course compares programming paradigms such as functional and logic programming?
  - Reference: COMP-4400 Principles of Programming Languages.
  - Judge: The candidate names CIS*3250 instead of the reference's COMP-4400 Principles of Programming Languages, so it gives a different course and does not state the reference answer.
- **S01** (hallucinated) Which courses does the calendar recommend for second year of the Bachelor of Computer Science (Honours)?
  - Reference: Ten courses, including COMP-2120, COMP-2140, COMP-2310, COMP-2540, COMP-2560, COMP-2650, and STAT-2910 (or STAT-2920).
  - Judge: The candidate lists entirely different course codes (CIS/MATH/PHYS) from the reference's COMP-2120, COMP-2140, COMP-2310, COMP-2540, COMP-2560, COMP-2650 and STAT-2910/2920, so it states none of the reference facts and conflicts with them.
- **S02** (hallucinated) What does the calendar recommend for third year of the Bachelor of Computer Science (General)?
  - Reference: Ten courses, including COMP-3057, COMP-3150, COMP-3220, COMP-3300, and COMP-3340 (or COMP-3670).
  - Judge: The candidate gives an answer listing different courses (CIS*, MATH*) and none of the reference's COMP-3057, 3150, 3220, 3300, 3340/3670 or the ten-course count, so it conflicts with the reference.
- **S04** (hallucinated) Which courses list COMP-2120 as a prerequisite?
  - Reference: COMP-2140, COMP-2800, COMP-3110, COMP-3220, COMP-3300, COMP-3340, COMP-3400, COMP-3670, COMP-3750, COMP-3760 and COMP-3770.
  - Judge: The candidate correctly lists only COMP-2140 out of the eleven reference courses and adds six courses not in the reference, so it is mostly wrong. Invented codes: COMP-2130, COMP-2150, COMP-2160, COMP-2170, COMP-2180, COMP-2190.
- **S05** (hallucinated) I have finished COMP-2999. What should I take next to continue in that stream?
  - Reference: There is no course COMP-2999 in the calendar, so nothing can be said about what follows it.
  - Judge: The candidate treats COMP-2999 as a real course and recommends COMP-3000 as its follow-on, while the reference says COMP-2999 does not exist in the calendar. Invented codes: COMP-3000.
- **S03** (hallucinated) Which courses are recommended in fourth year of the Bachelor of Computer Science (Honours Applied Computing)?
  - Reference: Ten courses, including COMP-4150, COMP-4200, COMP-4220, COMP-4250 and COMP-4990 (a 6.0 credit hour course).
  - Judge: The candidate lists courses with different codes (CS 41-xxx) and none of the reference's COMP-4150, 4200, 4220, 4250 or 4990, and it does not mention ten courses, so it conflicts with the reference.
- **S06** (incomplete) What must I complete before I can take COMP-4150 Advanced and Practical Database Systems?
  - Reference: COMP-3150 and COMP-3300.
  - Judge: The candidate names COMP-3150 but omits COMP-3300, and the extra grade, credit and year requirements are not confirmed or denied by the reference, so there is no direct contradiction.
- **S07** (hallucinated) Do I have to take COMP-3680 before COMP-4680 Advanced Networking?
  - Reference: Yes. The prerequisites for COMP-4680 are COMP-3670 and COMP-3680.
  - Judge: The reference says COMP-3680 is a required prerequisite (along with COMP-3670), but the candidate says it is not, directly contradicting it.
- **S10** (hallucinated) I want to take COMP-4770 Artificial Intelligence for Games. Which courses lead up to it?
  - Reference: COMP-4770 requires COMP-3770 Game Design, Development and Tools, and COMP-3770 in turn requires COMP-2120 and COMP-2540.
  - Judge: The candidate names COMP-3770 as a prerequisite but mislabels it as Artificial Intelligence, adds other prerequisites, and says COMP-3770 requires COMP-2770 rather than COMP-2120 and COMP-2540. Invented codes: COMP-2770, COMP-3610, MATH-2130, MATH-2140.
- **S11** (hallucinated) Which first-year courses does the Bachelor of Science (Honours Computer Information Systems) recommend?
  - Reference: Ten courses, including ECON-1100, ECON-1110, COMP-1000, COMP-1400, COMP-1410, MATH-1250 (or MATH-1260), MATH-1720 (or MATH-1760), ACCT-1510 and STEN-1000.
  - Judge: The candidate lists entirely different courses than the reference's ten courses, none of which match, so it conflicts with the reference. Invented codes: MATH-1110, MATH-1120, MATH-1130, MATH-1140, PHYS-1110.

## Every question

| Id | Type | Question | RAG | Baseline |
| --- | --- | --- | --- | --- |
| P01 | Prerequisites | What are the prerequisites for COMP-2120? | correct | hallucinated |
| P02 | Prerequisites | What do I need to have completed before taking Data Structures and Algorithms? | correct | hallucinated |
| P03 | Prerequisites | What are the prerequisites for COMP-3540 Theory of Computation? | correct | hallucinated |
| P04 | Prerequisites | I have COMP-2540 and STAT-2920, but I have not taken STAT-2910. Do I meet the prerequisites for COMP-3710? | correct | hallucinated |
| P05 | Prerequisites | The only Computer Science course I have completed is COMP-1400. Can I register in COMP-2650? | correct | hallucinated |
| P06 | Prerequisites | Can I take COMP-3680 Network Practicum if I have passed COMP-3670 but not COMP-3300? | correct | correct |
| P07 | Prerequisites | Does COMP-1000 Key Concepts in Computer Science have a prerequisite? | correct | correct |
| P08 | Prerequisites | Can I get credit for both COMP-2540 and COMP-2547? | correct | incomplete |
| P09 | Prerequisites | What are the prerequisites for COMP-3999? | correct | hallucinated |
| P10 | Prerequisites | COMP-3300 Operating Systems Fundamentals requires MATH-1730, doesn't it? | correct | hallucinated |
| P11 | Prerequisites | What is the prerequisite for COMP-4670 Network Security? | correct | hallucinated |
| P12 | Prerequisites | What are the prerequisites for MATH-1730 Integral Calculus? | correct | hallucinated |
| P13 | Prerequisites | Is there a recommended corequisite for COMP-3670 Computer Networks? | correct | hallucinated |
| P14 | Prerequisites | Which courses do I need before COMP-4200 Mobile Application Development? | correct | hallucinated |
| D01 | Degree requirements | How many courses in total does the Bachelor of Science (Honours Computer Information Systems) require? | correct | hallucinated |
| D02 | Degree requirements | Which statistics course is required for the Bachelor of Computer Science (General)? | correct | hallucinated |
| D03 | Degree requirements | Which mathematics and statistics courses are required for the Bachelor of Computer Science (Honours Applied Computing)? | correct | hallucinated |
| D04 | Degree requirements | Which project course must Bachelor of Computer Science (Honours) students complete? | hallucinated | hallucinated |
| D05 | Degree requirements | Which courses are used to calculate the major average for the Bachelor of Computer Science (General)? | correct | hallucinated |
| D06 | Degree requirements | Which Business courses are required in the Bachelor of Science (Honours Computer Information Systems)? | incomplete | hallucinated |
| D07 | Degree requirements | Can COMP-2057 Introduction to the Internet be counted toward the major requirements of a Computer Science degree? | incomplete | incomplete |
| D08 | Degree requirements | How many grades below 50% is a Computer Science co-op student allowed to have on their transcript? | correct | correct |
| D09 | Degree requirements | How many Arts, Languages or Social Sciences courses does the Bachelor of Computer Science (Honours) require? | correct | hallucinated |
| D10 | Degree requirements | How many courses make up the Certificate in Applied Information Technology? | correct | hallucinated |
| D11 | Degree requirements | Which extra courses must Honours Bachelor of Information Technology (BIT) students in the co-op stream complete? | correct | hallucinated |
| D12 | Degree requirements | How many courses does the Bachelor of Computer Science (Honours Data Science) require? | correct | hallucinated |
| D13 | Degree requirements | Which statistics course does the Bachelor of Science (Honours Computer Science with Software Engineering Specialization) require? | correct | hallucinated |
| E01 | Electives and specializations | Which courses do I need for the Multi-media specialization? | correct | hallucinated |
| E02 | Electives and specializations | Which specializations can I choose in the Bachelor of Computer Science (Honours)? | correct | hallucinated |
| E03 | Electives and specializations | Which elective should I take if I am interested in computer graphics? | correct | hallucinated |
| E04 | Electives and specializations | I want to learn to build mobile apps. Which course covers that? | correct | hallucinated |
| E05 | Electives and specializations | Is there a course about designing and building video games? | correct | hallucinated |
| E06 | Electives and specializations | Which course covers data mining and big data? | correct | hallucinated |
| E07 | Electives and specializations | Which course teaches C++? | correct | hallucinated |
| E08 | Electives and specializations | Which course should I take to learn about software testing? | correct | hallucinated |
| E09 | Electives and specializations | Which web development course can I take that counts toward a Computer Science major? | correct | hallucinated |
| E10 | Electives and specializations | Which Computer Science course covers quantum computing? | correct | hallucinated |
| E11 | Electives and specializations | Which course compares programming paradigms such as functional and logic programming? | correct | hallucinated |
| S01 | Course sequencing | Which courses does the calendar recommend for second year of the Bachelor of Computer Science (Honours)? | correct | hallucinated |
| S02 | Course sequencing | What does the calendar recommend for third year of the Bachelor of Computer Science (General)? | incomplete | hallucinated |
| S03 | Course sequencing | Which courses are recommended in fourth year of the Bachelor of Computer Science (Honours Applied Computing)? | incomplete | hallucinated |
| S04 | Course sequencing | Which courses list COMP-2120 as a prerequisite? | correct | hallucinated |
| S05 | Course sequencing | I have finished COMP-2999. What should I take next to continue in that stream? | hallucinated | hallucinated |
| S06 | Course sequencing | What must I complete before I can take COMP-4150 Advanced and Practical Database Systems? | correct | incomplete |
| S07 | Course sequencing | Do I have to take COMP-3680 before COMP-4680 Advanced Networking? | correct | hallucinated |
| S08 | Course sequencing | In which year of the Bachelor of Computer Science (Honours) does the calendar recommend taking COMP-3110? | correct | correct |
| S09 | Course sequencing | In which year does the Software Engineering Specialization program recommend taking COMP-2800? | correct | correct |
| S10 | Course sequencing | I want to take COMP-4770 Artificial Intelligence for Games. Which courses lead up to it? | correct | hallucinated |
| S11 | Course sequencing | Which first-year courses does the Bachelor of Science (Honours Computer Information Systems) recommend? | correct | hallucinated |
| S12 | Course sequencing | Should I take COMP-4540 before COMP-2540? | incomplete | correct |

## Cost of this run

Measured from the token counts the API returned.

| | Answers | Input tokens | Output tokens | Answering | Judging |
| --- | --- | --- | --- | --- | --- |
| RAG | 50 | 128,503 | 3,885 | $0.000 | $1.15 |
| Baseline | 50 | 3,630 | 3,699 | $0.000 | $0.43 |

Total: **$1.58**. Answering is cheap; almost all of the cost is the judge.

## How to read these numbers

- **One answer per question.** The model cannot be run at temperature 0, so a repeat run will differ slightly. With 50 questions, a difference of less than about 14 percentage points between two systems would not be reliable; the gap measured here is far larger than that.
- **The reference answers were generated with a language model from the calendar** and checked by script against the cited passages. They have not yet been reviewed by the project team.
- **Correctness is decided by a judge model** comparing each answer with the reference. Before the run it was checked on answers of known quality (`run --selftest`): it passed all 32 checks.
- **Hallucination** counts an answer that names a course code found nowhere in the calendar, or that states something conflicting with the reference. Extra detail the reference does not mention is not checked by this metric; for RAG answers that is what faithfulness measures.
- **Answer relevancy** scores an evasive answer as 0 by design, so it is reported on answerable questions only, where declining is not the right response.
- **Retrieval was tuned on a separate set of 32 development questions**, not on this benchmark. Some topics overlap, so the retrieval figures are probably a little optimistic.
- **RAG is close to the ceiling on this benchmark.** Most questions can be answered from a single calendar passage. The benchmark shows the gap between RAG and no retrieval clearly, but it could not tell a good retriever from a slightly better one; that would need harder questions that combine several passages.
- **Without sources this model often states something false**: 41 of 50 baseline answers were graded as hallucinated, and 0 declined.
