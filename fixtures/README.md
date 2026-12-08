# Synthetic portfolio fixtures

Aster Vale Cloud, Northbank Sync, and Meridian Signal are fictional organizations. The corpus contains 36 generated documents spanning PDF, DOCX, Markdown, and plain text. The document manifest contains scenario expectations and trusted fixture metadata. The standalone JSON control catalog defines original educational controls.

Regenerate the documents from the repository root after installing the backend dependencies.

```sh
python fixtures/build_corpus.py
```

Use an assessment date of 2026-12-08 to reproduce the original evidence status labels. Current assessments use the current date, so additional documents may become overdue or expire over time.
