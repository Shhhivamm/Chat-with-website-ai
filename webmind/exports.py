"""Local downloads built exclusively from the saved conversation."""
import re
from copy import deepcopy
from html import escape
from urllib.parse import quote, urlsplit

from bs4 import BeautifulSoup
from fastapi import HTTPException, Response
from markdown_it import MarkdownIt
from playwright.sync_api import Error, sync_playwright

MARKDOWN = MarkdownIt("commonmark", {"html": False}).enable("table")
TYPES = {"pdf": "application/pdf", "md": "text/markdown", "txt": "text/plain"}


def answer_html(answer):
    content = BeautifulSoup(MARKDOWN.render(answer), "html.parser")
    for image in content.find_all("img"):
        image.replace_with(image.get("alt", ""))
    return content


def text_answer(answer):
    content = answer_html(answer)
    for table in content.find_all("table"):
        rows = [[cell.get_text() for cell in row.select("td, th")] for row in table.select("tr")]
        if rows:
            table.replace_with("\n\n".join("\n".join(
                f"{header}: {value}" for header, value in zip(rows[0], row)) for row in rows[1:]))
    for link in content.find_all("a"):
        link.append(f' ({link.get("href", "")})')
    for item in content.find_all("li"):
        item.insert(0, "• ")
    for br in content.find_all("br"):
        br.replace_with("\n")
    return content.get_text().strip()


def text_export(chat, markdown):
    lines = [("# " if markdown else "") + chat["title"], ""]
    for i, turn in enumerate(chat["history"], 1):
        lines += [("## " if markdown else "") + f"Question {i}", "", turn["question"], "",
                  "**WebMind AI**" if markdown else "WebMind AI", "",
                  turn["answer"] if markdown else text_answer(turn["answer"]), ""]
        if turn["sources"]:
            lines += ["### Sources" if markdown else "Sources", ""]
        for n, src in enumerate(turn["sources"], 1):
            label = src.get("title") or urlsplit(src["url"]).hostname
            lines += [f'[{n}] {label}', "", src["url"], ""]
            for line in src["excerpt"].splitlines():
                lines.append(("> " if markdown else "  ") + line)
            lines.append("")
    return "\n".join(lines)


def printable_answer(answer):
    content = answer_html(answer)
    # Repeat the topic column when a comparison spans more than three pages of evidence.
    for table in content.select("table"):
        width = len(table.select("thead th"))
        if width <= 4:
            continue
        for start in range(1, width, 3):
            part = deepcopy(table)
            for row in part.select("tr"):
                for i, cell in enumerate(row.select("th,td")):
                    if i and not start <= i < start + 3:
                        cell.decompose()
            table.insert_before(part)
        table.decompose()
    return str(content)


def pdf_export(chat):
    body = ['<header>WEBMIND AI &nbsp; / &nbsp; RESEARCH CHAT</header>',
            f'<h1>{escape(chat["title"])}</h1>']
    for i, turn in enumerate(chat["history"], 1):
        body += [f'<h2>Question {i}</h2>', f'<div class="question">{escape(turn["question"])}</div>',
                 '<h3>WebMind AI</h3>', printable_answer(turn["answer"])]
        if turn["sources"]:
            body.append("<h3>Sources</h3>")
        for n, src in enumerate(turn["sources"], 1):
            url = escape(src["url"])
            title = escape(src.get("title") or urlsplit(src["url"]).hostname)
            body.append(f'<section><strong>[{n}] {title}</strong><a href="{url}">{url}</a>'
                        f'<div>{escape(src["excerpt"])}</div></section>')
    html = """<!doctype html><meta charset="utf-8"><style>
    body{font:11pt/1.52 "Segoe UI",sans-serif;color:#242137;overflow-wrap:anywhere;margin:0}
    header,h2,h3,a{color:#6241b9}header{font-size:9pt;letter-spacing:2px;font-weight:bold}
    h1{line-height:1.2;font-size:23pt}h2{font-size:13pt;border-top:1px solid #dad5ec;padding-top:14px}
    h3{font-size:11pt}h1,h2,h3,header,.question{break-after:avoid}
    div,pre{white-space:pre-wrap}section{font-size:9.5pt;border-left:3px solid #9674ef;
    padding:6px 12px;margin-bottom:12px;background:#f8f6ff;break-inside:avoid}
    section a{display:block;margin-bottom:5px}table{table-layout:fixed;width:100%;border-collapse:collapse;
    font-size:9.5pt;margin:12px 0}th,td{padding:7px;border:1px solid #dad5ec;vertical-align:top}
    th{background:#eeeafa;text-align:left}tr{break-inside:avoid}
    </style>""" + "".join(body)
    with sync_playwright() as pw:
        for channel in (None, "chrome", "msedge"):
            try:
                browser = pw.chromium.launch(channel=channel)
                break
            except Error:
                continue
        else:
            raise HTTPException(503, "Install Chromium with python -m playwright install chromium.")
        try:
            page = browser.new_page(java_script_enabled=False, offline=True)
            page.set_content(html)
            return page.pdf(format="A4", print_background=True, display_header_footer=True,
                            header_template="<span></span>",
                            footer_template='<div style="font-size:9px;margin:auto;color:#646078">WebMind AI · '
                                            '<span class="pageNumber"></span> / <span class="totalPages"></span></div>',
                            margin={"top":"18mm","bottom":"21mm","left":"18mm","right":"18mm"})
        finally:
            browser.close()


def download(chat, fmt):
    if fmt not in TYPES:
        raise HTTPException(400, "Choose PDF, Markdown or plain text.")
    content = pdf_export(chat) if fmt == "pdf" else text_export(chat, fmt == "md")
    name = re.sub(r'[^\w .-]', '', chat["title"])[:80].strip(". ") or "WebMind AI"
    return Response(content, media_type=TYPES[fmt], headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}.{fmt}",
        "Cache-Control": "no-store",
    })
