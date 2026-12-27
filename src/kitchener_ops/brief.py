"""Render ``reports/brief.md`` as a printable page, ``docs/brief.html``.

Only the markdown the brief uses is handled: headings, paragraphs, bold, italics, links and
bulleted or numbered lists. Print it to PDF from a browser, or headless:
``chrome --headless --print-to-pdf=reports/brief.pdf docs/brief.html``.
"""
from __future__ import annotations

import html
import re
from pathlib import Path

STYLE = """
  @page { size: letter; margin: 0.55in 0.6in; }
  body { font: 10.5pt/1.45 system-ui, -apple-system, "Segoe UI", sans-serif; color: #191919; max-width: 7.4in;
         margin: 24px auto; padding: 0 16px; }
  h1 { font-size: 17pt; line-height: 1.2; margin: 0 0 6px; }
  h2 { font-size: 12pt; margin: 14px 0 4px; padding-top: 8px; border-top: 1px solid #e7e7e7; }
  p { margin: 0 0 6px; }
  ul, ol { margin: 0 0 6px; padding-left: 20px; }
  li { margin: 0 0 2px; }
  a { color: #1b64be; }
  em { color: #555; }
  @media print { body { margin: 0; padding: 0; } a { text-decoration: none; } }
"""


def inline(text: str) -> str:
    t = html.escape(text, quote=False)
    t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", lambda m: f'<a href="{html.escape(m.group(2))}">{m.group(1)}</a>', t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", t)
    return t


def to_html(md: str, title: str) -> str:
    out, para, lst = [], [], None

    def flush():
        nonlocal para, lst
        if para:
            out.append(f"<p>{inline(' '.join(para))}</p>")
            para = []
        if lst:
            out.append(f"</{lst}>")
            lst = None

    for raw in md.splitlines():
        line = raw.rstrip()
        m_h = re.match(r"^(#{1,3})\s+(.*)", line)
        m_ul = re.match(r"^\s*[-*]\s+(.*)", line)
        m_ol = re.match(r"^\s*\d+\.\s+(.*)", line)
        if not line.strip():
            flush()
        elif m_h:
            flush()
            n = len(m_h.group(1))
            out.append(f"<h{n}>{inline(m_h.group(2))}</h{n}>")
        elif m_ul or m_ol:
            kind = "ul" if m_ul else "ol"
            if para:
                out.append(f"<p>{inline(' '.join(para))}</p>")
                para = []
            if lst != kind:
                if lst:
                    out.append(f"</{lst}>")
                out.append(f"<{kind}>")
                lst = kind
            out.append(f"<li>{inline((m_ul or m_ol).group(1))}</li>")
        else:
            if lst:
                out.append(f"</{lst}>")
                lst = None
            para.append(line.strip())
    flush()
    return (f'<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" '
            f'content="width=device-width, initial-scale=1">\n<title>{html.escape(title)}</title>\n<style>{STYLE}</style>\n'
            f"</head>\n<body>\n" + "\n".join(out) + "\n</body>\n</html>\n")


def write(src: Path = Path("reports/brief.md"), dest: Path = Path("docs/brief.html")) -> Path:
    md = src.read_text(encoding="utf-8")
    title = next((ln.lstrip("# ").strip() for ln in md.splitlines() if ln.startswith("# ")), "Brief")
    dest.write_text(to_html(md, title), encoding="utf-8")
    return dest
