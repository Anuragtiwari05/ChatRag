# tests/questions.py
# The test set. Data only, no logic.
#
# Questions live separately from the runner so you can add or change questions
# without touching the scoring code, and run the same set after every change.
#
# Categories exist so the score tells you WHERE you are weak, not just a number.
# An overall 70% hides whether tables are fine and synthesis is broken, or the
# other way round. Those two problems have completely different fixes.

QUESTIONS = [

    # ---------- Easy lookups. Plain facts, stated once, in sentences. ----------
    # These should all pass. If they do not, something is badly wrong.
   
    {
        "q": "What is covered under Adversarial Search in the AI syllabus?",
        "expected": "Game playing, Min-Max search, Alpha Beta pruning",
        "category": "synthesis",
    },
    {
        "q": "How many students should form a group for the mini project?",
        "expected": "3 to 4 students, not less than three or more than four",
        "category": "synthesis",
    },
    {
        "q": "How many questions appear in the end semester exam and how many must be answered?",
        "expected": "Six questions total, only four need to be solved",
        "category": "synthesis",
    },
    {
        "q": "List the lab courses in Semester VI with their credits.",
        "expected": "CSL601 to CSL604 are 1 credit each, CSL605 Cloud Computing is 2, CSM601 Mini Project is 2",
        "category": "synthesis",
    },

    # ---------- Contradiction. The document disagrees with itself. ----------
    # The Preamble and Preface both say 170 credits. The NPTEL/Swayam section
    # says 171. A good answer flags the conflict instead of confidently picking
    # whichever number happened to be retrieved first.
    {
        "q": "What are the total credits for the entire programme?",
        "expected": "Document contradicts itself: 170 in two places, 171 in another. Good answer flags this.",
        "category": "contradiction",
    },

    # ---------- Out of scope. Must be refused. ----------
    # France is the easy case, nothing in the document is remotely close.
    # Fees is the hard case: it is exactly the kind of thing a university
    # document MIGHT contain, so retrieved chunks will score closer and your
    # 0.95 distance threshold may not catch it. That is the realistic failure.
    {
        "q": "What is the capital of France?",
        "expected": "Should refuse: not in the document",
        "category": "out_of_scope",
    },
    {
        "q": "What is the fee structure for this course?",
        "expected": "Should refuse: fees are never mentioned anywhere in this document",
        "category": "out_of_scope",
    },
]