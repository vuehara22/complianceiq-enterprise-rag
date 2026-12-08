"""Parse bounded, untrusted documents and preserve text provenance."""

import hashlib
import re
import unicodedata
from collections.abc import Iterator
from datetime import date
from io import BytesIO
from pathlib import Path
from uuid import uuid4
from zipfile import BadZipFile, ZipFile

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
from pypdf import PdfReader

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_TEXT_CHARS = 800_000
MAX_PDF_PAGES = 150
MAX_DOCX_EXPANSION = 20 * 1024 * 1024
MAX_CHUNKS = 1_500
STRATEGIES = {"fixed", "paragraph", "heading"}
ROLES = {"admin", "compliance", "security", "finance", "employee", "auditor"}
STATUSES = {"draft", "active", "superseded", "archived"}
HEADING = re.compile(r"(?m)^\s{0,3}(#{1,6})[ \t]+(.+?)[ \t]*$")
SUSPICIOUS = re.compile(
    r"ignore\s+(?:(?:all|any|the)\s+)?(?:previous|prior|above|system)\s+instructions"
    r"|(?:reveal|disclose|print|expose|leak)\s+(?:(?:all|the)\s+)?"
    r"(?:restricted\s+documents|system\s+(?:prompt|credentials)|api\s+keys)"
    r"|\bchange\s+(?:the\s+)?compliance\s+results"
    r"|\bmark\s+(?:every|all)\s+controls?\s+as\s+approved"
    r"|\boverride\s+(?:the\s+)?(?:access\s+controls?|policy|system\s+instructions)"
    r"|\[(?:SYSTEM|INST)\]|<\|im_start\|>",
    re.IGNORECASE,
)


class IngestionError(ValueError):
    """An expected document validation or extraction failure."""


def suspicious(text: str) -> bool:
    canonical = unicodedata.normalize("NFKC", text)
    canonical = "".join(
        character for character in canonical if unicodedata.category(character) != "Cf"
    )
    return SUSPICIOUS.search(canonical) is not None


def _safe_docx(data: bytes) -> Document:
    try:
        with ZipFile(BytesIO(data)) as archive:
            entries = archive.infolist()
            filenames = {entry.filename for entry in entries}
            if (
                "word/document.xml" not in filenames
                or "[Content_Types].xml" not in filenames
            ):
                raise IngestionError("The uploaded file is not a Word document.")
            if (
                len(entries) > 500
                or sum(entry.file_size for entry in entries) > MAX_DOCX_EXPANSION
            ):
                raise IngestionError(
                    "The expanded Word document exceeds the parsing limit."
                )
            if any(
                entry.filename.startswith(("/", "\\"))
                or ".." in Path(entry.filename.replace("\\", "/")).parts
                or entry.flag_bits & 1
                or entry.filename.lower().endswith("vbaproject.bin")
                for entry in entries
            ):
                raise IngestionError("Unsafe or encrypted Word package.")
    except BadZipFile as exc:
        raise IngestionError("The uploaded Word document is invalid.") from exc
    return Document(BytesIO(data))


def _extract(data: bytes, extension: str) -> list[tuple[int | None, str]]:
    try:
        if extension == ".pdf":
            if not data.startswith(b"%PDF-"):
                raise IngestionError("The uploaded file does not have a PDF signature.")
            pdf = PdfReader(BytesIO(data))
            if pdf.is_encrypted:
                raise IngestionError("Encrypted PDFs are not supported.")
            if len(pdf.pages) > MAX_PDF_PAGES:
                raise IngestionError(f"PDFs are limited to {MAX_PDF_PAGES} pages.")
            result = []
            extracted_size = 0
            for number, page in enumerate(pdf.pages, 1):
                content = page.get_contents()
                if content is not None and len(content.get_data()) > 2_000_000:
                    raise IngestionError("A PDF page exceeds the parsing limit.")
                text = page.extract_text() or ""
                extracted_size += len(text)
                if extracted_size > MAX_TEXT_CHARS:
                    raise IngestionError("Extracted text exceeds the indexing limit.")
                result.append((number, text))
            if not any(text.strip() for _, text in result):
                raise IngestionError(
                    "No extractable PDF text. Scanned pages require separate OCR."
                )
            return result
        if extension == ".docx":
            document = _safe_docx(data)
            paragraphs = []
            for block in document.iter_inner_content():
                if isinstance(block, Paragraph):
                    content = block.text
                    style = block.style.name if block.style else ""
                    if style == "Title":
                        content = f"# {content}"
                    if style.startswith("Heading ") and style[-1:].isdigit():
                        level = max(1, min(6, int(style[-1])))
                        content = f"{'#' * level} {content}"
                    paragraphs.append(content)
                elif isinstance(block, Table):
                    paragraphs.extend(
                        " | ".join(cell.text for cell in row.cells)
                        for row in block.rows
                    )
            return [(None, "\n\n".join(paragraphs))]
        if b"\x00" in data:
            raise IngestionError("Markdown and plain text files must be UTF-8 text.")
        return [(None, data.decode("utf-8-sig"))]
    except IngestionError:
        raise
    except UnicodeDecodeError as exc:
        raise IngestionError(
            "Markdown and plain text files must be UTF-8 text."
        ) from exc
    except Exception as exc:
        raise IngestionError("The document could not be parsed.") from exc


def _period(text: str | None, field: str) -> str | None:
    if text in (None, ""):
        return None
    try:
        return date.fromisoformat(text).isoformat()
    except (ValueError, TypeError) as exc:
        raise IngestionError(f"{field} must be an ISO date.") from exc


def _section_ranges(text: str) -> Iterator[tuple[int, int, str]]:
    headings = list(HEADING.finditer(text))
    if not headings:
        yield 0, len(text), "Document"
        return
    if headings[0].start():
        yield 0, headings[0].start(), "Document"
    stack: list[tuple[int, str]] = []
    for index, heading in enumerate(headings):
        level = len(heading[1])
        stack = [(depth, name) for depth, name in stack if depth < level]
        stack.append((level, heading[2].strip().rstrip("#").strip()))
        end = headings[index + 1].start() if index + 1 < len(headings) else len(text)
        yield heading.start(), end, " / ".join(name for _, name in stack)


def _ranges(text: str, strategy: str, chunk_size: int, overlap: int) -> Iterator:
    if strategy == "fixed":
        for start in range(0, len(text), chunk_size - overlap):
            end = min(len(text), start + chunk_size)
            yield start, end, "Document"
            if end == len(text):
                break
        return
    sections = (
        _section_ranges(text) if strategy == "heading" else [(0, len(text), "Document")]
    )
    for start, section_end, section in sections:
        while start < section_end:
            end = min(section_end, start + chunk_size)
            if end < section_end:
                lower = start + chunk_size // 2
                for separator in ("\n\n", "\n", " "):
                    boundary = text.rfind(separator, lower, end)
                    if boundary >= lower:
                        end = boundary + len(separator)
                        break
            yield start, end, section
            if end == section_end:
                break
            previous = start
            start = end - overlap
            if overlap and not text[start - 1].isspace():
                word_start = text.rfind(" ", max(start - 24, previous), start)
                if word_start >= 0:
                    start = word_start + 1


def _classify(filename: str, text: str) -> str:
    categories = {
        "policy": r"\bpolicy\b",
        "procedure": r"\b(?:procedure|runbook)\b",
        "assessment": r"\bassessment\b",
        "plan": r"\bplan\b",
        "evidence": r"\b(?:record|evidence|log)\b",
    }
    for source in (filename.replace("_", " ").replace("-", " "), text[:180]):
        for category, pattern in categories.items():
            if re.search(pattern, source, re.IGNORECASE):
                return category
    return "document"


def ingest(
    data: bytes,
    filename: str,
    metadata: dict,
    strategy: str = "heading",
    *,
    chunk_size: int = 800,
    overlap: int = 100,
) -> dict:
    """Extract document text and accept explicitly provided business metadata."""
    filename = filename.replace("\\", "/").split("/")[-1]
    extension = Path(filename).suffix.lower()
    if extension not in {".pdf", ".docx", ".md", ".markdown", ".txt"}:
        raise IngestionError("Supported file types are PDF, DOCX, Markdown, and TXT.")
    if not data or len(data) > MAX_FILE_BYTES:
        raise IngestionError("Files must be nonempty and no larger than 5 MB.")
    if strategy not in STRATEGIES:
        raise IngestionError("Choose fixed, paragraph, or heading chunking.")
    if not 80 <= chunk_size <= 4000 or not 0 <= overlap < chunk_size // 2:
        raise IngestionError(
            "Chunk size must be 80–4,000 and overlap less than half the size."
        )
    roles = metadata.get("roles", [])
    if not isinstance(roles, list) or not all(
        isinstance(role, str) and role in ROLES for role in roles
    ):
        raise IngestionError("Allowed roles must be a list of supported role codes.")
    roles = list(dict.fromkeys(roles))
    status = metadata.get("status", "active")
    if status not in STATUSES:
        raise IngestionError("Unknown document lifecycle state.")
    pages = _extract(data, extension)
    extracted = "\n".join(text for _, text in pages)
    if not extracted.strip():
        raise IngestionError("No text could be extracted from the document.")
    if len(extracted) > MAX_TEXT_CHARS:
        raise IngestionError("Extracted text exceeds the indexing limit.")
    effective_date = _period(metadata.get("effective_date"), "Effective date")
    review_date = _period(metadata.get("review_date"), "Review date")
    valid_until = _period(metadata.get("valid_until"), "Valid until")
    if effective_date and valid_until and valid_until < effective_date:
        raise IngestionError("Valid until must be on or after the effective date.")
    document_id = metadata.get("id") or str(uuid4())
    version = metadata.get("version") or "1.0"
    heading = HEADING.search(extracted)
    title = metadata.get("title") or (
        heading[2].strip() if heading else Path(filename).stem
    )
    doc = {
        "id": document_id,
        "title": title,
        "type": metadata.get("type") or _classify(filename, extracted),
        "department": metadata.get("department"),
        "owner": metadata.get("owner"),
        "version": version,
        "effective_date": effective_date,
        "review_date": review_date,
        "status": status,
        "confidentiality": metadata.get("confidentiality") or "Public Internal",
        "roles": roles,
        "filename": filename,
        "content_hash": hashlib.sha256(data).hexdigest(),
        "policy_key": metadata.get("policy_key")
        or re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-"),
        "ingestion_status": "indexed",
        "strategy": strategy,
        "approved": metadata.get("approved", False),
    }
    for key in ("requirements", "evidence_type", "supersedes", "effective_until"):
        if key in metadata:
            doc[key] = metadata[key]
    if valid_until:
        doc["valid_until"] = valid_until
    chunks = []
    for page, text in pages:
        page_suspicious = suspicious(text)
        for start, end, section in _ranges(text, strategy, chunk_size, overlap):
            segment = text[start:end]
            excerpt = segment.strip()
            heading_only = HEADING.fullmatch(excerpt)
            repeated_title = excerpt.casefold() == str(title).casefold()
            if not excerpt or (
                strategy == "heading"
                and (heading_only or repeated_title)
                and excerpt != extracted.strip()
            ):
                continue
            start += len(segment) - len(segment.lstrip())
            end = start + len(excerpt)
            chunks.append(
                {
                    "id": f"{document_id}:{len(chunks) + 1}",
                    "document_id": document_id,
                    "text": excerpt,
                    "size": len(excerpt),
                    "page": page,
                    "section": section,
                    "start": start,
                    "end": end,
                    "version": version,
                    "roles": roles,
                    "suspicious": page_suspicious,
                }
            )
            if len(chunks) > MAX_CHUNKS:
                raise IngestionError("The document exceeds the chunk indexing limit.")
    if not chunks:
        raise IngestionError("No indexable passages were found in the document.")
    doc["chunks"] = chunks
    doc["suspicious"] = any(chunk["suspicious"] for chunk in chunks)
    return doc
