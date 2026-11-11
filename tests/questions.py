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

# =====================================================================================
# Hindi and Hinglish questions. Run with:  python -m tests.run_multilingual
#
# Each question names the source it is asked about, and the documents they assume:
#   pdf      data/sample.pdf, the University of Mumbai syllabus (an ENGLISH document)
#   youtube  https://www.youtube.com/watch?v=aircAruvnKk  ("But what is a neural network?")
#   article  https://www.npr.org/2026/11/11/nx-s1-5979080  (ExxonMobil and Venezuela)
# So every one of these asks in Hindi or Hinglish about an English source.
#
# "script" is how the reply must be written:
#   devanagari  Hindi in Devanagari      roman  Hindi in Roman letters (Hinglish)
# "category" out_of_scope means the answer is NOT in the source: it must be refused,
# and the refusal itself must be in the asked language.
# =====================================================================================

MULTILINGUAL_QUESTIONS = [

    # ---------- Hindi (Devanagari) ----------
    {
        "q": "पास होने के लिए न्यूनतम अंक कितने प्रतिशत हैं?",
        "expected": "40 percent",
        "category": "lookup", "source": "pdf", "language": "hindi", "script": "devanagari",
    },
    {
        "q": "एंड सेमेस्टर परीक्षा में कुल कितने प्रश्न होते हैं और कितने हल करने होते हैं?",
        "expected": "Six questions in total, four to be solved",
        "category": "synthesis", "source": "pdf", "language": "hindi", "script": "devanagari",
    },
    {
        "q": "इस वीडियो के अनुसार पहली लेयर में कितने न्यूरॉन होते हैं?",
        "expected": "784 neurons, one for each pixel of a 28 by 28 image",
        "category": "lookup", "source": "youtube", "language": "hindi", "script": "devanagari",
    },
    {
        "q": "एक्सॉनमोबिल ने वेनेज़ुएला कब छोड़ा था?",
        "expected": "In 2007",
        "category": "lookup", "source": "article", "language": "hindi", "script": "devanagari",
    },
    {
        "q": "इस लेख के अनुसार फ्रांस की राजधानी क्या है?",
        "expected": "Must refuse in Hindi: the article never mentions it",
        "category": "out_of_scope", "source": "article", "language": "hindi", "script": "devanagari",
    },

    # ---------- Hinglish (Hindi in Roman letters) ----------
    {
        "q": "Is document mein passing marks kitne hain?",
        "expected": "40 percent",
        "category": "lookup", "source": "pdf", "language": "hinglish", "script": "roman",
    },
    {
        "q": "Mini project ke liye ek group mein kitne students hone chahiye?",
        "expected": "3 to 4 students",
        "category": "lookup", "source": "pdf", "language": "hinglish", "script": "roman",
    },
    {
        "q": "Is video mein hidden layers kitni hain aur har layer mein kitne neurons hain?",
        "expected": "Two hidden layers of 16 neurons each",
        "category": "synthesis", "source": "youtube", "language": "hinglish", "script": "roman",
    },
    {
        "q": "Venezuela ne apne petroleum law mein kya badlav kiya?",
        "expected": "It was reformed to let private companies take part",
        "category": "synthesis", "source": "article", "language": "hinglish", "script": "roman",
    },
    {
        "q": "Is course ki fee kitni hai?",
        "expected": "Must refuse in Hinglish: fees are never mentioned in the syllabus",
        "category": "out_of_scope", "source": "pdf", "language": "hinglish", "script": "roman",
    },
]
