#!/usr/bin/env python3
"""Minimal zero-dependency Markdown -> static HTML generator for /writing/."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POSTS_DIR = ROOT / "writing" / "posts"
WRITING_DIR = ROOT / "writing"
SITE_URL = "https://ma-zilin.github.io"

THEME_INIT_SCRIPT = "<script>(function(){try{var t=localStorage.getItem('theme');if(t==='light'||t==='dark')document.documentElement.setAttribute('data-theme',t);}catch(e){}})();</script>"

THEME_TOGGLE_BTN = """    <button class="theme-toggle" type="button" aria-label="Switch to light mode">
      <svg class="icon-sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.93 4.93l1.41 1.41m11.32 11.32 1.41 1.41M2 12h2m16 0h2M4.93 19.07l1.41-1.41m11.32-11.32 1.41-1.41"/></svg>
      <svg class="icon-moon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12.79A9 9 0 1 1 11.21 3a7 7 0 0 0 9.79 9.79z"/></svg>
    </button>"""

KATEX_HEAD = """    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css" crossorigin="anonymous">
    <script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js" crossorigin="anonymous"></script>
    <script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/contrib/auto-render.min.js" crossorigin="anonymous"
      onload="renderMathInElement(document.body, {delimiters: [{left: '$$', right: '$$', display: true}, {left: '$', right: '$', display: false}], throwOnError: false});"></script>"""


@dataclass
class Heading:
    level: int
    anchor: str
    text: str


@dataclass
class Post:
    slug: str
    title: str
    date: str
    lang: str
    summary: str
    body_html: str
    headings: list[Heading]
    has_math: bool


def parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    meta: dict[str, str] = {}
    end_idx = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end_idx = i
            break
        if ":" in lines[i]:
            key, val = lines[i].split(":", 1)
            meta[key.strip().lower()] = val.strip().strip('"').strip("'")
    if end_idx is None:
        return {}, text
    return meta, "\n".join(lines[end_idx + 1 :]).lstrip("\n")


def strip_markdown_inline(text: str) -> str:
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"[*_~]+", "", text)
    return text.strip()


def make_anchor(text: str, used: dict[str, int]) -> str:
    base = re.sub(r"[^\w\u4e00-\u9fff-]+", "-", text.lower()).strip("-")
    if not base:
        base = "section"
    count = used.get(base, 0) + 1
    used[base] = count
    return base if count == 1 else f"{base}-{count}"


def render_inline(text: str, placeholders: dict[str, str]) -> str:
    code_tokens: dict[str, str] = {}

    def _sub_code(m: re.Match[str]) -> str:
        tok = f"@@INLINECODE{len(code_tokens)}@@"
        code_tokens[tok] = f"<code>{html.escape(m.group(1))}</code>"
        return tok

    text = re.sub(r"`([^`\n]+)`", _sub_code, text)
    escaped = html.escape(text)

    escaped = re.sub(
        r"!\[([^\]]*)\]\(([^)\s]+)\)",
        lambda m: f'<figure><img src="{m.group(2)}" alt="{m.group(1)}">'
        + (f"<figcaption>{m.group(1)}</figcaption>" if m.group(1) else "")
        + "</figure>",
        escaped,
    )

    def _sub_link(m: re.Match[str]) -> str:
        label, url = m.group(1), m.group(2)
        if url.startswith(("http://", "https://")):
            return f'<a class="ext" href="{url}" target="_blank" rel="noopener noreferrer">{label}</a>'
        return f'<a href="{url}">{label}</a>'

    escaped = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", _sub_link, escaped)
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<em>\1</em>", escaped)
    escaped = re.sub(r"~~([^~]+)~~", r"<del>\1</del>", escaped)

    for tok, val in code_tokens.items():
        escaped = escaped.replace(tok, val)
    for tok, val in placeholders.items():
        escaped = escaped.replace(tok, val)
    return escaped


def render_markdown(md: str) -> tuple[str, list[Heading], bool]:
    placeholders: dict[str, str] = {}
    headings: list[Heading] = []
    used_anchors: dict[str, int] = {}
    has_math = False

    def _stash(content: str) -> str:
        tok = f"@@PH{len(placeholders)}@@"
        placeholders[tok] = content
        return tok

    def _sub_fence(m: re.Match[str]) -> str:
        lang = m.group(1).strip()
        code = html.escape(m.group(2).rstrip("\n"))
        cls = f' class="language-{html.escape(lang)}"' if lang else ""
        return "\n\n" + _stash(f"<pre><code{cls}>{code}</code></pre>") + "\n\n"

    md = re.sub(r"```([^\n`]*)\n(.*?)```", _sub_fence, md, flags=re.DOTALL)

    def _sub_display_math(m: re.Match[str]) -> str:
        nonlocal has_math
        has_math = True
        inner = html.escape(m.group(1).strip())
        return "\n\n" + _stash(f'<div class="math-block">$$\n{inner}\n$$</div>') + "\n\n"

    md = re.sub(r"\$\$(.*?)\$\$", _sub_display_math, md, flags=re.DOTALL)

    def _sub_inline_math(m: re.Match[str]) -> str:
        nonlocal has_math
        has_math = True
        return _stash(f"${html.escape(m.group(1))}$")

    md = re.sub(r"(?<!\\)\$(?!\s)([^$\n]+?)(?<!\s)\$", _sub_inline_math, md)

    lines = md.splitlines()
    out: list[str] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        if re.fullmatch(r"@@PH\d+@@", stripped):
            out.append(placeholders[stripped])
            i += 1
            continue

        if re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", stripped):
            out.append("<hr>")
            i += 1
            continue

        hm = re.match(r"^(#{1,4})\s+(.+)$", stripped)
        if hm:
            level = len(hm.group(1))
            raw_title = hm.group(2).strip()
            plain = strip_markdown_inline(raw_title)
            anchor = make_anchor(plain, used_anchors)
            if level in (2, 3):
                headings.append(Heading(level=level, anchor=anchor, text=plain))
            content = render_inline(raw_title, placeholders)
            out.append(f'<h{level} id="{html.escape(anchor)}">{content}</h{level}>')
            i += 1
            continue

        if stripped.startswith(">"):
            quote_lines: list[str] = []
            while i < n and lines[i].strip().startswith(">"):
                quote_lines.append(re.sub(r"^>\s?", "", lines[i].strip()))
                i += 1
            inner = "<br>".join(render_inline(ql, placeholders) for ql in quote_lines)
            out.append(f"<blockquote><p>{inner}</p></blockquote>")
            continue

        if (
            "|" in stripped
            and i + 1 < n
            and re.match(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$", lines[i + 1])
        ):
            def _split_row(r: str) -> list[str]:
                r = r.strip().strip("|")
                return [c.strip() for c in r.split("|")]

            headers = _split_row(stripped)
            i += 2
            rows: list[list[str]] = []
            while i < n and "|" in lines[i] and lines[i].strip():
                rows.append(_split_row(lines[i]))
                i += 1
            th_html = "".join(f"<th>{render_inline(h, placeholders)}</th>" for h in headers)
            body_rows = "".join(
                "<tr>" + "".join(f"<td>{render_inline(c, placeholders)}</td>" for c in row) + "</tr>"
                for row in rows
            )
            out.append(
                f'<div class="table-wrap"><table><thead><tr>{th_html}</tr></thead>'
                f"<tbody>{body_rows}</tbody></table></div>"
            )
            continue

        if re.match(r"^[-*]\s+", stripped):
            items: list[str] = []
            while i < n and re.match(r"^\s*[-*]\s+", lines[i]):
                item_text = re.sub(r"^\s*[-*]\s+", "", lines[i])
                items.append(f"<li>{render_inline(item_text, placeholders)}</li>")
                i += 1
            out.append("<ul>\n" + "\n".join(items) + "\n</ul>")
            continue

        if re.match(r"^\d+\.\s+", stripped):
            items = []
            while i < n and re.match(r"^\s*\d+\.\s+", lines[i]):
                item_text = re.sub(r"^\s*\d+\.\s+", "", lines[i])
                items.append(f"<li>{render_inline(item_text, placeholders)}</li>")
                i += 1
            out.append("<ol>\n" + "\n".join(items) + "\n</ol>")
            continue

        para_lines: list[str] = []
        while i < n:
            cur = lines[i].strip()
            if (
                not cur
                or re.fullmatch(r"@@PH\d+@@", cur)
                or re.match(r"^(#{1,4}\s+|[-*]\s+|\d+\.\s+|>)", cur)
                or re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", cur)
            ):
                break
            para_lines.append(cur)
            i += 1
        out.append(f"<p>{render_inline(' '.join(para_lines), placeholders)}</p>")

    return "\n".join(out), headings, has_math


def format_date(date_str: str) -> str:
    return date_str.replace("-", ".")


def build_toc_html(headings: list[Heading]) -> str:
    if len(headings) < 2:
        return ""
    items = "\n".join(
        f'              <li class="toc-l{h.level}"><a href="#{html.escape(h.anchor)}">{html.escape(h.text)}</a></li>'
        for h in headings
    )
    return f"""      <aside class="toc-aside" aria-label="Table of contents">
        <details class="toc" open>
          <summary>Contents</summary>
          <nav>
            <ol class="toc-list">
{items}
            </ol>
          </nav>
        </details>
      </aside>
"""


def build_post_html(post: Post) -> str:
    katex_block = f"\n{KATEX_HEAD}" if post.has_math else ""
    desc = html.escape(post.summary or post.title)
    title_esc = html.escape(post.title)
    date_disp = format_date(post.date)
    canonical = f"{SITE_URL}/writing/{post.slug}/"
    toc_block = build_toc_html(post.headings)
    return f"""<!DOCTYPE html>
<html lang="{html.escape(post.lang)}">
  <head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta name="author" content="Ma Zilin">
    <meta name="description" content="{desc}">
    <meta name="color-scheme" content="dark light">
    <meta property="og:type" content="article">
    <meta property="og:title" content="{title_esc}">
    <meta property="og:description" content="{desc}">
    <meta property="og:url" content="{html.escape(canonical)}">
    <meta name="twitter:card" content="summary">
    <link rel="canonical" href="{html.escape(canonical)}">
    <title>{title_esc} — Ma Zilin</title>
    <link rel="shortcut icon" href="../../images/favicon/favicon.ico" type="image/x-icon">
    {THEME_INIT_SCRIPT}
    <link rel="stylesheet" href="../../stylesheet.css">{katex_block}
  </head>

  <body>
{THEME_TOGGLE_BTN}
    <main class="container container-article">
      <nav class="back-nav" aria-label="Breadcrumb">
        <a class="back-link" href="../">← Writing</a>
      </nav>

      <article class="article">
        <header class="article-header">
          <h1 class="article-title">{title_esc}</h1>
          <time class="article-date" datetime="{html.escape(post.date)}">{html.escape(date_disp)}</time>
        </header>

        <div class="article-body">
{toc_block}        <div class="prose">
{post.body_html}
        </div>
        </div>
      </article>

      <footer class="article-footer">
        <a class="back-link" href="../">← Back to Writing</a>
        <span>© 2026 Ma Zilin</span>
      </footer>
    </main>
    <script src="../../theme.js" defer></script>
  </body>
</html>
"""


def build_index_html(posts: list[Post]) -> str:
    if posts:
        items = "\n".join(
            f'          <li class="writing-item">\n'
            f'            <time datetime="{html.escape(p.date)}">{html.escape(format_date(p.date))}</time>\n'
            f'            <a href="{html.escape(p.slug)}/">{html.escape(p.title)}</a>\n'
            f"          </li>"
            for p in posts
        )
        list_html = f'        <ul class="writing-list">\n{items}\n        </ul>'
    else:
        list_html = '        <p class="writing-empty">To be continued.</p>'

    canonical = f"{SITE_URL}/writing/"
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
  <head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta name="author" content="Ma Zilin">
    <meta name="description" content="Writing and technical notes by Ma Zilin.">
    <meta name="color-scheme" content="dark light">
    <meta property="og:type" content="website">
    <meta property="og:title" content="Writing — Ma Zilin">
    <meta property="og:description" content="Writing and technical notes by Ma Zilin.">
    <meta property="og:url" content="{html.escape(canonical)}">
    <meta name="twitter:card" content="summary">
    <link rel="canonical" href="{html.escape(canonical)}">
    <title>Writing — Ma Zilin</title>
    <link rel="shortcut icon" href="../images/favicon/favicon.ico" type="image/x-icon">
    {THEME_INIT_SCRIPT}
    <link rel="stylesheet" href="../stylesheet.css">
  </head>

  <body>
{THEME_TOGGLE_BTN}
    <main class="container">
      <nav class="back-nav" aria-label="Breadcrumb">
        <a class="back-link" href="../">← Ma Zilin</a>
      </nav>

      <section class="writing-header">
        <h1>Writing</h1>
      </section>

      <section class="section">
{list_html}
      </section>

      <footer class="footer-meta">
        <span>© 2026 Ma Zilin</span>
      </footer>
    </main>
    <script src="../theme.js" defer></script>
  </body>
</html>
"""


def main() -> None:
    POSTS_DIR.mkdir(parents=True, exist_ok=True)
    posts: list[Post] = []

    for md_path in sorted(POSTS_DIR.glob("*.md")):
        if md_path.name.startswith("_"):
            continue
        raw = md_path.read_text(encoding="utf-8")
        meta, body = parse_frontmatter(raw)
        if meta.get("draft", "").lower() in {"true", "1", "yes"}:
            continue

        slug = meta.get("slug") or md_path.stem
        title = meta.get("title") or slug
        date = meta.get("date") or "1970-01-01"
        lang = meta.get("lang") or "zh-CN"
        summary = meta.get("summary") or ""

        body_html, headings, has_math = render_markdown(body)
        posts.append(
            Post(
                slug=slug,
                title=title,
                date=date,
                lang=lang,
                summary=summary,
                body_html=body_html,
                headings=headings,
                has_math=has_math,
            )
        )

    posts.sort(key=lambda p: (p.date, p.slug), reverse=True)

    for post in posts:
        post_dir = WRITING_DIR / post.slug
        post_dir.mkdir(parents=True, exist_ok=True)
        (post_dir / "index.html").write_text(build_post_html(post), encoding="utf-8")

    (WRITING_DIR / "index.html").write_text(build_index_html(posts), encoding="utf-8")
    print(f"Built {len(posts)} post(s) into {WRITING_DIR}")


if __name__ == "__main__":
    main()
