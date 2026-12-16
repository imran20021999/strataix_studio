"""Text extraction and chunking, with small in-memory fixtures."""

import io

import pytest
from docx import Document
from pypdf import PdfWriter

from app.knowledge.chunk import chunk_text
from app.knowledge.extract import ExtractionError, extract_text, supported_name


def test_plain_text_and_markdown_are_read_as_utf8():
    assert extract_text("héllo\nworld".encode(), "notes.txt") == "héllo\nworld"
    assert "# Title" in extract_text(b"# Title\nbody", "readme.md")


def test_html_drops_scripts_and_keeps_text():
    html = b"<html><script>var x=1;</script><style>p{}</style><p>Hello</p><p>World</p></html>"
    text = extract_text(html, "page.html")
    assert "Hello" in text and "World" in text
    assert "var x" not in text


def test_docx_paragraphs_and_tables():
    document = Document()
    document.add_paragraph("First paragraph")
    table = document.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "Cell A"
    table.rows[0].cells[1].text = "Cell B"
    buffer = io.BytesIO()
    document.save(buffer)

    text = extract_text(buffer.getvalue(), "doc.docx")
    assert "First paragraph" in text and "Cell A" in text and "Cell B" in text


def test_pdf_without_text_has_a_clear_error():
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    buffer = io.BytesIO()
    writer.write(buffer)

    with pytest.raises(ExtractionError, match="no text layer"):
        extract_text(buffer.getvalue(), "scan.pdf")


def test_unsupported_names_are_refused():
    assert supported_name("a.pdf") and supported_name("a.DOCX") and supported_name("a.md")
    assert not supported_name("a.exe")


def test_chunks_respect_size_and_overlap():
    paragraphs = [" ".join(f"w{p}_{i}" for i in range(40)) for p in range(10)]
    chunks = chunk_text("\n\n".join(paragraphs), max_words=100, overlap=20)

    assert len(chunks) > 1
    assert all(len(chunk.split()) <= 100 for chunk in chunks)
    # The tail of one chunk repeats at the start of the next.
    tail = chunks[0].split()[-5:]
    assert all(word in chunks[1] for word in tail)


def test_one_huge_paragraph_is_split():
    chunks = chunk_text(" ".join(["word"] * 2500), max_words=1000, overlap=150)
    assert len(chunks) >= 3
    assert all(len(chunk.split()) <= 1000 for chunk in chunks)


def test_too_many_chunks_is_an_error():
    with pytest.raises(ExtractionError):
        chunk_text(" ".join(["word"] * 3000), max_words=1, overlap=0)
