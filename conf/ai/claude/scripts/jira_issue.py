#!/usr/bin/env python3
"""Fetch Jira issue info, comments, attachments and linked pages via REST API."""

import argparse
import base64
import json
import os
import re
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


def make_session() -> tuple[str, str]:
    """Return (base_url, auth_header). Fail fast if env vars missing."""
    missing = [v for v in ("JIRA_URL", "JIRA_EMAIL", "JIRA_AUTH_TOKEN") if not os.environ.get(v)]
    if missing:
        print(f"Error: missing env vars: {', '.join(missing)}", file=sys.stderr)
        print("Set JIRA_URL and JIRA_EMAIL in ~/.claude/settings.json under 'env'.", file=sys.stderr)
        print("Set JIRA_AUTH_TOKEN in ~/.claude/settings.local.json under 'env'.", file=sys.stderr)
        sys.exit(1)
    base_url = os.environ["JIRA_URL"].rstrip("/")
    creds = base64.b64encode(
        f"{os.environ['JIRA_EMAIL']}:{os.environ['JIRA_AUTH_TOKEN']}".encode()
    ).decode()
    return base_url, f"Basic {creds}"


def http_json(url: str, auth_header: str) -> Any:
    req = urllib.request.Request(
        url, headers={"Authorization": auth_header, "Accept": "application/json"}
    )
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read())


def jira_get(path: str, base_url: str, auth_header: str) -> Any:
    try:
        return http_json(f"{base_url}{path}", auth_header)
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        print(f"HTTP {e.code} for {path}: {body}", file=sys.stderr)
        sys.exit(1)


def adf_to_md(node: dict, _list_depth: int = 0) -> str:
    """Convert Atlassian Document Format node to Markdown string."""
    t = node.get("type", "")
    content = node.get("content", [])

    if t == "doc":
        parts = [adf_to_md(c) for c in content]
        return "\n\n".join(p for p in parts if p.strip())

    if t == "paragraph":
        return "".join(adf_to_md(c) for c in content)

    if t == "text":
        text = node.get("text", "")
        for mark in node.get("marks", []):
            mt = mark["type"]
            if mt == "strong":
                text = f"**{text}**"
            elif mt == "em":
                text = f"*{text}*"
            elif mt == "code":
                text = f"`{text}`"
            elif mt == "strike":
                text = f"~~{text}~~"
            elif mt == "link":
                href = mark.get("attrs", {}).get("href", "")
                text = f"[{text}]({href})"
        return text

    if t == "heading":
        level = node.get("attrs", {}).get("level", 1)
        return "#" * level + " " + "".join(adf_to_md(c) for c in content)

    if t == "hardBreak":
        return "\n"

    if t == "rule":
        return "---"

    if t == "mention":
        return node.get("attrs", {}).get("text", "@mention")

    if t == "emoji":
        return node.get("attrs", {}).get("text", "")

    if t in ("inlineCard", "blockCard", "embedCard"):
        url = node.get("attrs", {}).get("url", "")
        return f"<{url}>" if url else ""

    if t == "blockquote":
        inner = "\n\n".join(adf_to_md(c) for c in content)
        return "\n".join(f"> {line}" for line in inner.splitlines())

    if t == "codeBlock":
        lang = node.get("attrs", {}).get("language", "")
        code = "".join(c.get("text", "") for c in content if c.get("type") == "text")
        return f"```{lang}\n{code}\n```"

    if t == "bulletList":
        prefix = "  " * _list_depth + "- "
        lines = []
        for item in content:
            item_parts = [adf_to_md(c, _list_depth + 1) for c in item.get("content", [])]
            lines.append(prefix + "\n".join(item_parts))
        return "\n".join(lines)

    if t == "orderedList":
        prefix_base = "  " * _list_depth
        lines = []
        for i, item in enumerate(content, 1):
            item_parts = [adf_to_md(c, _list_depth + 1) for c in item.get("content", [])]
            lines.append(f"{prefix_base}{i}. " + "\n".join(item_parts))
        return "\n".join(lines)

    if t == "table":
        rows = []
        for row in content:
            cells = []
            for cell in row.get("content", []):
                cell_text = (
                    " ".join(adf_to_md(c) for c in cell.get("content", [])).replace("\n", " ")
                )
                cells.append(cell_text)
            rows.append("| " + " | ".join(cells) + " |")
            if len(rows) == 1:
                rows.append("| " + " | ".join("---" for _ in cells) + " |")
        return "\n".join(rows)

    if t in ("mediaSingle", "mediaGroup"):
        for child in content:
            if child.get("type") == "media":
                alt = child.get("attrs", {}).get("alt", "")
                return f"[attachment: {alt}]" if alt else "[attachment]"
        return "[media]"

    return "".join(adf_to_md(c) for c in content)


_PLAIN_URL = re.compile(r"https?://[^\s<>()\[\]\"'`]+")


def adf_urls(node: dict) -> list[str]:
    """Every URL in an ADF tree: link marks, smart-link cards and plain text."""
    urls = []
    if node.get("type") == "text":
        urls += [u.rstrip(".,;:!?") for u in _PLAIN_URL.findall(node.get("text", ""))]
    if node.get("type") in ("inlineCard", "blockCard", "embedCard") and (
        url := node.get("attrs", {}).get("url")
    ):
        urls.append(url)
    urls += [m["attrs"]["href"] for m in node.get("marks", []) if m["type"] == "link"]
    for child in node.get("content", []):
        urls += adf_urls(child)
    return urls


_FIELDS = ",".join([
    "summary",
    "description",
    "status",
    "assignee",
    "reporter",
    "priority",
    "labels",
    "components",
    "issuetype",
    "created",
    "updated",
    "comment",
    "attachment",
    "issuelinks",
])


def all_comments(key: str, comment_field: dict, base_url: str, auth: str) -> list[dict]:
    """The issue's comments; the embedded field holds only the first page."""
    comments: list[dict] = comment_field["comments"]
    if comment_field["total"] <= len(comments):
        return comments
    comments = []
    while True:
        path = f"/rest/api/3/issue/{key}/comment?startAt={len(comments)}&maxResults=100"
        page = jira_get(path, base_url, auth)
        comments += page["comments"]
        if not page["comments"] or len(comments) >= page["total"]:
            return comments


def _fmt_date(iso: str | None) -> str:
    return iso[:10] if iso else "—"


def _display_name(user: dict | None) -> str:
    if not user:
        return "Unassigned"
    return user.get("displayName", user.get("emailAddress", "Unknown"))


def _issue_link_line(link: dict) -> str:
    if "outwardIssue" in link:
        relation, other = link["type"]["outward"], link["outwardIssue"]
    else:
        relation, other = link["type"]["inward"], link["inwardIssue"]
    return f"- {relation} **{other['key']}**: {other['fields']['summary']}"


def format_issue_markdown(issue: dict) -> str:
    f = issue["fields"]
    key = issue["key"]
    lines = [
        f"# {key}: {f.get('summary', '')}",
        "",
        (
            f"**Status:** {f['status']['name']}  |  "
            f"**Type:** {f['issuetype']['name']}  |  "
            f"**Priority:** {(f.get('priority') or {}).get('name', '—')}"
        ),
        (
            f"**Assignee:** {_display_name(f.get('assignee'))}  |  "
            f"**Reporter:** {_display_name(f.get('reporter'))}"
        ),
        f"**Created:** {_fmt_date(f.get('created'))}  |  **Updated:** {_fmt_date(f.get('updated'))}",
    ]
    if f.get("labels"):
        lines.append(f"**Labels:** {', '.join(f['labels'])}")
    if f.get("components"):
        lines.append(f"**Components:** {', '.join(c['name'] for c in f['components'])}")

    lines += ["", "## Description", ""]
    desc = f.get("description")
    lines.append(adf_to_md(desc) if desc else "_No description._")

    if issue_links := f.get("issuelinks"):
        lines += ["", f"## Linked issues ({len(issue_links)})", ""]
        lines += [_issue_link_line(link) for link in issue_links]

    attachments = f.get("attachment", [])
    if attachments:
        lines += ["", f"## Attachments ({len(attachments)})", ""]
        for att in attachments:
            size_kb = att.get("size", 0) // 1024
            lines.append(f"- **{att['filename']}** ({size_kb} KB)")
        lines.append(
            f"\n_To download: `python3 ~/.claude/scripts/jira_issue.py {key} download`_"
        )

    comments = (f.get("comment") or {}).get("comments", [])
    if comments:
        lines += ["", f"## Comments ({len(comments)})", ""]
        for c in comments:
            author = _display_name(c.get("author"))
            date = _fmt_date(c.get("created"))
            lines.append(f"### {author} — {date}")
            lines.append("")
            body = c.get("body")
            lines.append(adf_to_md(body) if body else "_empty_")
            lines.append("")

    return "\n".join(lines)


_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}


def local_names(attachments: list[dict]) -> dict[str, str]:
    """Attachment id -> local file name; duplicate names get an id prefix."""
    names = [Path(att["filename"]).name for att in attachments]  # strip directories
    return {
        att["id"]: f"{att['id']}-{name}" if names.count(name) > 1 else name
        for att, name in zip(attachments, names)
    }


def local_files_section(attachments: list[dict], att_dir: Path) -> str:
    """Every attachment: linked when downloaded, flagged when not."""
    lines = ["", "## Local Files", ""]
    names = local_names(attachments)
    for att in attachments:
        name = names[att["id"]]
        path = att_dir / name
        if not path.exists():
            lines.append(f"- {name} — not downloaded (failed or skipped)")
        elif path.suffix.lower() in _IMAGE_EXTS:
            lines.append(f"![{name}](<{path}>)")
        else:
            lines.append(f"- [{name}](<{path}>)")
    return "\n".join(lines)


_LOCAL_LINK = re.compile(r"\]\((?!https?:|<)([^)]+)\)")


def linked_pages_section(links_dir: Path) -> str:
    """The ``links`` index (every URL with its fetch outcome), paths rebased."""
    index = links_dir / "index.md"
    if not index.exists():
        return f"\n\n## Linked pages\n\n_Not fetched: no {index}._"
    entries = index.read_text(encoding="utf-8").splitlines()[2:]  # drop "# Links from" + blank
    rebased = [_LOCAL_LINK.sub(lambda m: f"](<{links_dir / m.group(1)}>)", e) for e in entries]
    return "\n".join(["", "", "## Linked pages", "", *rebased])


def from_fetch(
    key: str, as_json: bool, att_dir: Path | None, links_dir: Path | None, base_url: str, auth: str
) -> str:
    issue = jira_get(f"/rest/api/3/issue/{key}?fields={_FIELDS}", base_url, auth)
    if as_json:
        return json.dumps(issue, indent=2)
    comment_field = issue["fields"]["comment"]
    comment_field["comments"] = all_comments(key, comment_field, base_url, auth)
    md = format_issue_markdown(issue)
    if att_dir:
        md += local_files_section(issue["fields"].get("attachment", []), att_dir)
    if links_dir:
        md += linked_pages_section(links_dir)
    return md


def from_download(key: str, target_dir: str | None, base_url: str, auth: str) -> None:
    issue = jira_get(f"/rest/api/3/issue/{key}?fields=attachment", base_url, auth)
    attachments = issue["fields"].get("attachment", [])
    if not attachments:
        print(f"No attachments on {key}.")
        return

    safe_key = "".join(c for c in key if c.isalnum() or c == "-")
    dest = Path(target_dir).resolve() if target_dir else Path(f"/tmp/jira/{safe_key}")
    dest.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {len(attachments)} attachment(s) to {dest}/")

    names = local_names(attachments)
    for att in attachments:
        filename = names[att["id"]]
        out_path = dest / filename
        if not out_path.resolve().is_relative_to(dest.resolve()):
            print(f"  ✗ {filename}: skipped (path traversal attempt)", file=sys.stderr)
            continue
        req = urllib.request.Request(
            att["content"],
            headers={"Authorization": auth},
        )
        try:
            with urllib.request.urlopen(req) as resp:
                data = resp.read()  # whole body first: a failed read leaves no partial file
        except urllib.error.HTTPError as e:
            print(f"  ✗ {filename}: HTTP {e.code}", file=sys.stderr)
            continue
        except urllib.error.URLError as e:
            print(f"  ✗ {filename}: {e.reason}", file=sys.stderr)
            continue
        out_path.write_bytes(data)
        print(f"  ✓ {filename} ({len(data) // 1024} KB)")

    print(f"Done. Files in: {dest}")


_CONFLUENCE_PAGE_PATH = re.compile(r"/wiki/spaces/[^/]+/pages/(\d+)(?:/.*)?")


def confluence_page_id(url: str, base_url: str) -> str | None:
    """Page id of a Confluence page on the Jira site, else None.

    shortcut: only same-site Confluence Cloud page URLs; tiny links (/wiki/x/...)
    and other hosts are listed, not fetched. Add resolvers when they show up.
    """
    parts = urllib.parse.urlsplit(url)
    if parts.netloc != urllib.parse.urlsplit(base_url).netloc:
        return None
    if match := _CONFLUENCE_PAGE_PATH.fullmatch(parts.path):
        return match.group(1)
    if parts.path == "/wiki/pages/viewpage.action":
        page_ids = urllib.parse.parse_qs(parts.query).get("pageId", [])  # optional param
        return page_ids[0] if page_ids and page_ids[0].isdigit() else None
    return None


def save_link(url: str, dest: Path, base_url: str, auth: str) -> str:
    """Fetch ``url`` into ``dest`` if we can; return its index status."""
    if (page_id := confluence_page_id(url, base_url)) is None:
        return "not fetched (only Confluence pages on the Jira site are)"
    api = f"{base_url}/wiki/api/v2/pages/{page_id}?body-format=atlas_doc_format"
    try:
        page = http_json(api, auth)
    except urllib.error.HTTPError as e:
        return f"not fetched (HTTP {e.code})"
    except urllib.error.URLError as e:
        return f"not fetched ({e.reason})"
    except json.JSONDecodeError:
        return "not fetched (response is not JSON)"
    # the API returns a representation only when it is available
    if not (adf := page["body"].get("atlas_doc_format")):
        return "not fetched (no ADF body for this page)"
    body = adf_to_md(json.loads(adf["value"]))
    path = dest / f"confluence-{page_id}.md"
    path.write_text(f"# {page['title']}\n\nSource: <{url}>\n\n{body}\n", encoding="utf-8")
    return f"[{page['title']}]({path.name})"


def from_links(key: str, target_dir: str, base_url: str, auth: str) -> None:
    issue = jira_get(f"/rest/api/3/issue/{key}?fields=description,comment", base_url, auth)
    fields = issue["fields"]
    docs = [c["body"] for c in all_comments(key, fields["comment"], base_url, auth)]
    if fields["description"]:
        docs.insert(0, fields["description"])
    remote = jira_get(f"/rest/api/3/issue/{key}/remotelink", base_url, auth)
    urls = [u for doc in docs for u in adf_urls(doc)] + [r["object"]["url"] for r in remote]
    urls = list(dict.fromkeys(urls))
    dest = Path(target_dir).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    index = [f"# Links from {key}", ""]
    if not urls:  # still written, so an old index never outlives its links
        index.append("_No links in the description, comments or remote links._")
    for url in urls:
        status = save_link(url, dest, base_url, auth)
        index.append(f"- <{url}> — {status}")
        print(f"  {url}: {status}")
    (dest / "index.md").write_text("\n".join(index) + "\n", encoding="utf-8")
    print(f"Done. Index: {dest / 'index.md'}")


def self_test() -> None:
    base = "https://acme.atlassian.net"
    assert confluence_page_id(f"{base}/wiki/spaces/ENG/pages/123/Design", base) == "123"
    assert confluence_page_id(f"{base}/wiki/pages/viewpage.action?pageId=45", base) == "45"
    assert confluence_page_id("https://other.net/wiki/spaces/ENG/pages/1/x", base) is None
    assert confluence_page_id(f"{base}/browse/PROJ-1", base) is None
    assert confluence_page_id(f"{base}/browse/PROJ-1?pageId=9", base) is None
    assert confluence_page_id(f"{base}/browse/PROJ-1#/wiki/spaces/A/pages/9", base) is None
    doc = {
        "type": "doc",
        "content": [
            {
                "type": "paragraph",
                "content": [
                    {"type": "text", "text": "spec", "marks": [{"type": "link", "attrs": {"href": "https://a"}}]},
                    {"type": "inlineCard", "attrs": {"url": "https://b"}},
                ],
            },
            {"type": "blockCard", "attrs": {"url": "https://c"}},
            {"type": "codeBlock", "content": [{"type": "text", "text": "see https://d/x."}]},
        ],
    }
    assert adf_urls(doc) == ["https://a", "https://b", "https://c", "https://d/x"], adf_urls(doc)
    issue = {
        "key": "P-1",
        "fields": {
            "summary": "S",
            "status": {"name": "Open"},
            "issuetype": {"name": "Spike"},
            "description": None,
            "comment": {"comments": [{"author": None, "created": None, "body": doc}]},
            "issuelinks": [
                {"type": {"outward": "blocks"}, "outwardIssue": {"key": "P-2", "fields": {"summary": "T"}}}
            ],
        },
    }
    md = format_issue_markdown(issue)
    assert "## Comments (1)" in md and "- blocks **P-2**: T" in md, md
    with tempfile.TemporaryDirectory() as tmp:
        att = Path(tmp) / "attachments"
        att.mkdir()
        (att / "ok.txt").write_text("x")
        atts = [{"id": "1", "filename": "ok.txt"}, {"id": "2", "filename": "gone.pdf"}]
        files = local_files_section(atts, att)
        assert f"- [ok.txt](<{att / 'ok.txt'}>)" in files and "- gone.pdf — not downloaded" in files, files
        dupes = [{"id": "7", "filename": "a.png"}, {"id": "8", "filename": "dir/a.png"}]
        assert local_names(dupes) == {"7": "7-a.png", "8": "8-a.png"}
        linked = Path(tmp) / "linked"
        assert "_Not fetched" in linked_pages_section(linked)
        linked.mkdir()
        (linked / "index.md").write_text(
            "# Links from P-1\n\n- <https://x/wiki/spaces/A/pages/1> — [Design](confluence-1.md)\n"
            "- <https://docs.google.com/d/9> — not fetched (only Confluence pages on the Jira site are)\n"
        )
        section = linked_pages_section(linked)
        assert f"[Design](<{linked / 'confluence-1.md'}>)" in section and "docs.google.com" in section, section
    print("self-test passed")


def main() -> None:
    if sys.argv[1:] == ["--self-test"]:
        self_test()
        return
    parser = argparse.ArgumentParser(description="Fetch Jira issue data")
    parser.add_argument("key", help="Issue key, e.g. PROJ-123")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Output raw JSON")
    parser.add_argument(
        "--attachment-dir",
        default=None,
        metavar="DIR",
        help="Append a Local Files section: each attachment in DIR, or flagged as missing",
    )
    parser.add_argument(
        "--links-dir",
        default=None,
        metavar="DIR",
        help="Append a Linked pages section from DIR/index.md (written by `links`)",
    )
    sub = parser.add_subparsers(dest="command")
    dl = sub.add_parser("download", help="Download attachments")
    dl.add_argument("--dir", default=None, help="Target directory (default: /tmp/jira/<KEY>/)")
    ln = sub.add_parser(
        "links", help="Save linked Confluence pages and index every link in the issue"
    )
    ln.add_argument("--dir", required=True, help="Target directory, e.g. <ticket>/data/linked")
    args = parser.parse_args()

    if "-" not in args.key:
        print(
            f"Error: '{args.key}' doesn't look like a full ticket ID.\n"
            "Expected format: PROJECT-NNN (e.g. PROJ-123).",
            file=sys.stderr,
        )
        sys.exit(1)

    base_url, auth = make_session()

    if args.command == "download":
        from_download(args.key, args.dir, base_url, auth)
    elif args.command == "links":
        from_links(args.key, args.dir, base_url, auth)
    else:
        att_dir = Path(args.attachment_dir) if args.attachment_dir else None
        links_dir = Path(args.links_dir) if args.links_dir else None
        print(from_fetch(args.key, args.as_json, att_dir, links_dir, base_url, auth))


if __name__ == "__main__":
    main()
