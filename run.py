# run.py
from app.pdf_reader import read_pdf
from app.chunker import chunk_pages

pages = read_pdf("data/sample.pdf")
chunks = chunk_pages(pages)

print("Pages:", len(pages))
print("Chunks:", len(chunks))

print("\n---- Chunk 0 ----")
print("Page:", chunks[0]["page"])
print(chunks[0]["text"][:300])

print("\n---- Chunk 1 ----")
print("Page:", chunks[1]["page"])
print(chunks[1]["text"][:300])

print("\n---- End of chunk 0 ----")
print(chunks[0]["text"][-300:])     # last 300 characters

print("\n---- Start of chunk 1 ----")
print(chunks[1]["text"][:300])      # first 300 characters