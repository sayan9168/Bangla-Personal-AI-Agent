"""Plain text from HTML, PDF, DOCX and text files."""
import io
import re
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree

from pypdf import PdfReader
from pypdf.errors import PyPdfError

MAX_PDF_PAGES = 100
MAX_TEXT_CHARS = 500_000
_WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def extract_text(filename: str, data: bytes) -> str:
    """Raises ValueError when the file has no readable text."""
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf" or data[:5] == b"%PDF-":
        text = _pdf(data)
    elif suffix == ".docx":
        text = _docx(data)
    elif b"\0" in data[:4096]:
        raise ValueError(f"cannot read this kind of file ({suffix or 'binary'})")
    else:
        text = data.decode("utf-8-sig", errors="replace")
        if suffix in (".html", ".htm"):
            text = html_to_text(text)
    return text[:MAX_TEXT_CHARS]


def _pdf(data: bytes) -> str:
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise ValueError("the PDF is password protected")
        pages, size = [], 0
        for page in reader.pages[:MAX_PDF_PAGES]:
            pages.append(page.extract_text() or "")
            size += len(pages[-1])
            if size > MAX_TEXT_CHARS:
                break
    except ValueError:
        raise
    except (PyPdfError, KeyError, TypeError, AttributeError, IndexError, RecursionError) as exc:
        raise ValueError(f"the PDF is damaged: {exc}") from None
    text = "\n\n".join(pages).strip()
    if not text:
        raise ValueError("the PDF has no text, it is probably a scan. Send photos of the pages")
    return text


def _docx(data: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            with archive.open("word/document.xml") as f:
                xml = f.read(20_000_001)
        if len(xml) > 20_000_000:  # also stops zip bombs
            raise ValueError("the document is too large")
        root = ElementTree.fromstring(xml)
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError, RuntimeError):
        raise ValueError("the DOCX file is damaged") from None
    parts = []
    for node in root.iter():
        if node.tag == f"{_WORD}t":
            parts.append(node.text or "")
        elif node.tag == f"{_WORD}tab":
            parts.append("\t")
        elif node.tag in (f"{_WORD}p", f"{_WORD}br"):
            parts.append("\n")
    return "".join(parts).strip()


class _TextParser(HTMLParser):
    SKIP = {"script", "style", "noscript", "template", "svg", "nav", "footer"}
    BLOCK = {"p", "br", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "article", "section"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.title = ""
        self._skip = []
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip.append(tag)
        elif tag == "title":
            self._in_title = True
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self._skip:  # tolerate unclosed tags inside
            del self._skip[self._skip.index(tag) :]
        elif tag == "title":
            self._in_title = False
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    parser = _TextParser()
    parser.feed(html)
    parser.close()
    lines = (" ".join(line.split()) for line in "".join(parser.parts).splitlines())
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    title = " ".join(parser.title.split())
    return f"{title}\n\n{text}".strip() if title else text
