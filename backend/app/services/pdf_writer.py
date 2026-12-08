"""A tiny pure-Python PDF writer (text only) - used to create the demo PDFs.

Why our own? The previous library (PyMuPDF) ships a compiled DLL that Windows
Smart App Control can block. Plain Python can't be blocked that way.

How a PDF is built (simplified):
  1. numbered OBJECTS:   catalog -> page list -> pages; a font; text "content streams"
  2. an XREF table:      the byte position where each object starts
  3. a TRAILER:          tells the reader which object is the catalog
Text is drawn with commands like:  BT /F1 12 Tf 50 780 Td (Hello) Tj ET
"""
import textwrap

PAGE_W, PAGE_H, MARGIN = 595, 842, 50  # A4 in points (1/72 inch)


def _escape(text: str) -> str:
    """Inside a PDF string, backslash and brackets must be escaped."""
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def text_pdf(blocks: list[tuple[str, float]]) -> bytes:
    """Make a PDF from (text, font_size) blocks. Lines wrap; pages are added as needed."""
    pages: list[list[str]] = [[]]
    y = PAGE_H - MARGIN
    for text, size in blocks:
        leading = size * 1.4
        chars_per_line = max(20, int((PAGE_W - 2 * MARGIN) / (size * 0.5)))  # Helvetica averages ~0.5 em per char
        for paragraph in text.split("\n"):
            if "\f" in paragraph:  # explicit page break (note: "\f".strip() == "", so test for it directly)
                if pages[-1]:
                    pages.append([])
                y = PAGE_H - MARGIN
                continue
            for line in textwrap.wrap(paragraph, chars_per_line) or [""]:
                if y < MARGIN:  # page full -> start a new one
                    pages.append([])
                    y = PAGE_H - MARGIN
                pages[-1].append(f"BT /F1 {size} Tf {MARGIN} {y:.1f} Td ({_escape(line)}) Tj ET")
                y -= leading
        y -= size * 0.6  # small gap between blocks

    # Object numbers: 1 catalog, 2 page list, 3 font, then (page, content) pairs
    objects: list[bytes] = [b"", b"", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    page_ids = []
    for lines in pages:
        stream = "\n".join(lines).encode("cp1252", errors="replace")
        page_id, content_id = len(objects) + 1, len(objects) + 2
        page_ids.append(page_id)
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_W} {PAGE_H}] "
                       f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>".encode())
        objects.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
    objects[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(f'{i} 0 R' for i in page_ids)}] /Count {len(page_ids)} >>".encode()

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref_at = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref_at)
    return bytes(out)
