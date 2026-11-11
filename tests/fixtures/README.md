# Evaluation fixtures

The three sources that `evaluate_auto.py` asks questions about. The questions, expected
answers and expected locations are in `tests/eval_set.json`.

| Source | File or link | Where it comes from |
| --- | --- | --- |
| PDF | `syllabus.pdf` | The University of Mumbai syllabus for Bachelor of Engineering in Computer Engineering, Third Year, Semester VI (revised for 2021-2022). 36 pages, about 10,000 words. A public university document, kept here only as a test input. The original download address was not recorded. |
| Article | `article.html` | A saved copy of the English Wikipedia page "Chandrayaan-3", fetched on 2026-11-11 with `fetch_article.py`. Wikipedia text is available under the [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) licence. |
| YouTube video | link only: https://www.youtube.com/watch?v=aircAruvnKk | "But what is a neural network? | Deep learning chapter 1" by 3Blue1Brown. Nothing from the video is stored here. `evaluate_auto.py --setup` has the app's real video pipeline watch it. |

## Why a saved copy for the article, and a link for the video

- **Article.** Web pages change and disappear. A saved copy means every run, on any machine,
  reads the same text. It is still read by the app's real extraction code.
- **Video.** A video cannot be stored in the repository. The app's own pipeline watches it,
  so the transcript can differ slightly from one setup to the next, mostly in the timestamps.
  That is why a video citation counts as correct if its chunk starts within a small window
  around the moment in the video (75 seconds before to 15 seconds after, see `evaluate_auto.py`).

## Refresh the article copy

```bash
python tests/fixtures/fetch_article.py
```

If the page is refreshed, check the expected sections in `tests/eval_set.json` again: the
section numbers come from how the app splits the text.
