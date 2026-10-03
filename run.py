# run.py
from app.answerer import answer_question

questions = [
    "what are the passing marks",
    "what is the capital of France",
    "what is taught in the artificial intelligence course",
]

for q in questions:
    result = answer_question(q)
    print("=" * 60)
    print("Q:", q)
    print("A:", result["answer"])
    print("Sources:", result["sources"])
    print()