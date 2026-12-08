# Chunking and provenance

```mermaid
flowchart LR
    Upload[PDF, DOCX, Markdown, TXT] --> Validate[Validate size and format]
    Validate --> Parse[Extract page or text content]
    Parse --> Metadata[Hash bytes and bind metadata]
    Metadata --> Split[Split into bounded source spans]
    Split --> Store[Store text, offsets, scope, and version]
    Store --> Inspect[Authorized chunk and citation viewer]
```

| Strategy | Boundary behavior |
|---|---|
| Fixed | Character windows at the configured size and overlap |
| Paragraph | Prefer blank-line boundaries and then line or word boundaries |
| Heading aware | Preserve Markdown or derived DOCX heading hierarchy and use paragraph-style windows inside long sections |

The defaults are 800 characters and 100 characters of overlap. The ingestion interface accepts a chunking strategy. Internal callers can set the size and overlap within validated limits. Overlap preserves context at boundaries, and headings improve source navigation. No semantic boundary model decides chunks. Markdown and text remain UTF-8 and DOCX is converted into extracted text with Markdown-like headings. A heading-only section is omitted when the file has other content. PDF text retains one-based page numbers. Section paths are derived when the extracted text has explicit headings.

Offsets are character spans in the extracted, page-local text, so the original bytes can differ in encoding and layout. DOCX and plain text use one virtual text stream without a page reference. Unknown owners, departments, effective dates, and review dates remain unset when metadata is absent. A title can come from a heading or filename. Filename/title classification uses a small keyword heuristic. The platform records SHA-256 of the uploaded file bytes for duplicate detection. Encrypted or image-only PDFs require a separate processing path, and the current parser does not implement OCR.

Reproduce the chunking comparison from the repository root:

```sh
PYTHONPATH=backend python -m app.chunk_study
```

For PowerShell, set `$env:PYTHONPATH = "backend"` before invoking the module. The comparison uses identical source bytes, metadata, lexical configuration, and labeled queries across strategies. It reports chunk counts and document-level Recall@5, Precision@5, MRR, and nDCG@5. Fixed and paragraph behavior can coincide on a small corpus when a document already fits in a single window. Long structured enterprise documents need their own validation.

## Executed synthetic comparison

The benchmark run on December 8, 2026 used 45 labeled queries with relevant documents and identical lexical settings.

| Strategy | Chunks | Recall@5 | Precision@5 | MRR | nDCG@5 |
|---|---:|---:|---:|---:|---:|
| Fixed | 45 | 0.9926 | 0.2267 | 0.9778 | 0.9727 |
| Paragraph | 45 | 0.9926 | 0.2267 | 0.9778 | 0.9727 |
| Heading aware | 103 | 0.9926 | 0.2267 | 0.9630 | 0.9685 |

Heading-aware indexing preserves section navigation and exposes more precise evidence spans. Fixed and paragraph ranking produced slightly higher nDCG in this lexical comparison. The default favors section provenance for the source viewer.
