# run.py
# A small manual experiment: search the same question with and without
# reranking and print both top 5 lists side by side, so you can SEE what the
# reranker changes. Not used by the web app.
#
# Usage:  python run.py   (a PDF must already be uploaded into chroma_db)

from app.retriever import retrieve

question = "what are the passing marks"

print("WITHOUT RERANKING")
for i, h in enumerate(retrieve(question, use_rerank=False)[:5], start=1):
    print(f"{i}. page {h['page']}  dist {h['distance']:.3f}  {h['text'][:80]}")

print("\nWITH RERANKING")
for i, h in enumerate(retrieve(question, use_rerank=True), start=1):
    print(f"{i}. page {h['page']}  score {h['rerank_score']:.3f}  "
          f"(was rank {h['original_rank']})  {h['text'][:80]}")
