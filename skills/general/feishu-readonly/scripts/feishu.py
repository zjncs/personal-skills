#!/usr/bin/env python3
"""Read Feishu Docs with the official CLI and package their local assets."""
import argparse
from functools import partial
import json
from html.parser import HTMLParser
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from urllib.parse import quote, urlsplit

TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,255}\Z")
DOC_PATH = re.compile(r"/(?:docx|wiki)/[A-Za-z0-9_-]+/?\Z")
MEDIA_TAG = (r"""<(?P<kind>img|source|whiteboard)\b(?:[^>"']|"[^"]*"|'[^']*')*>"""
             r"(?:\s*</(?P=kind)\s*>)?")
EXTERNAL_IMAGE = re.compile(r"!\[[^\]\n]*\]\(<?https?://", re.I)
CODE_OR_TAG = re.compile(
    r"(?P<fence>^[ ]{0,3}(?P<marker>`{3,}|~{3,})[^\n]*\n"
    r"[\s\S]*?(?:^[ ]{0,3}(?P=marker)[`~]*[ \t]*$|\Z))"
    r"|(?P<code>(?P<ticks>`+)[^`\n]+(?P=ticks))"
    r"|(?P<tag>" + MEDIA_TAG + r")",
    re.M | re.I,
)


def document_id(value):
    if TOKEN.fullmatch(value):
        return value
    try:
        url = urlsplit(value)
        host = url.hostname or ""
        allowed = any(host == base or host.endswith("." + base)
                      for base in ("feishu.cn", "larksuite.com"))
        if (url.scheme == "https" and allowed and not url.username and not url.password
                and url.port in (None, 443) and DOC_PATH.fullmatch(url.path)):
            return value
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("请提供飞书 /docx/、/wiki/ 链接或文档 token")


def find_cli():
    configured = os.environ.get("FEISHU_CLI")
    if configured and Path(configured).is_absolute() and os.access(configured, os.X_OK):
        return configured
    found = shutil.which("lark-cli")
    if found:
        return found
    candidate = Path.home() / ".local/bin/lark-cli"
    if os.access(candidate, os.X_OK):
        return str(candidate)
    raise ValueError("找不到 lark-cli，请安装官方 @larksuite/cli")


def call(cli, args, cwd=None):
    result = subprocess.run([cli, *args], cwd=cwd, capture_output=True,
                            text=True, timeout=90, check=False)
    try:
        payload = json.loads(result.stdout)
    except ValueError:
        raise ValueError("CLI 未返回有效 JSON，请检查登录状态、版本和网络") from None
    if not isinstance(payload, dict):
        raise ValueError("CLI 返回了意外的 JSON 结构")
    if result.returncode or payload.get("ok") is False:
        error = payload.get("error")
        fields = [error.get(key) for key in ("type", "code", "message", "hint")
                  if isinstance(error, dict)]
        detail = " ".join(str(item) for item in fields if item is not None)
        raise ValueError(detail[:500] or f"CLI 请求失败（退出码 {result.returncode}）")
    return payload


def fetch(cli, doc):
    payload = call(cli, ["docs", "+fetch", "--as", "user", "--doc", doc,
                         "--doc-format", "markdown"])
    document = payload.get("data", {}).get("document", {})
    if not isinstance(document.get("content"), str):
        raise ValueError("CLI 响应未包含 Markdown 文档")
    return document


class MediaAttributes(HTMLParser):
    def handle_starttag(self, tag, attrs):
        self.kind = tag
        self.attrs = dict(attrs)


def label(value):
    value = " ".join(value.split())
    return re.sub(r"([\\\[\]<>&`*_|])", r"\\\1", value)


def replace_media(match, *, cli, root, refs, cache, issues):
    if not match.group("tag"):
        return match.group()
    parser = MediaAttributes()
    parser.feed(match.group())
    kind, attrs = parser.kind, parser.attrs
    ref = attrs.get("ref") or attrs.get("data-ref")
    group = refs.get(kind, {}) if isinstance(refs, dict) else {}
    linked = group.get(ref, {}) if isinstance(group, dict) else {}
    if isinstance(linked, dict):
        attrs = {**linked, **attrs}
    token = attrs.get("token") or attrs.get("file_token") or attrs.get("whiteboard_id")
    if not token and kind == "img":
        token = attrs.get("src")
    name = next((v for v in (attrs.get("caption"), attrs.get("alt"), attrs.get("name"))
                 if isinstance(v, str) and v.strip()),
                {"img": "图片", "whiteboard": "画板", "source": "附件"}[kind])
    if not isinstance(token, str) or not TOKEN.fullmatch(token):
        issues.append({"kind": kind, "name": name, "reason": "没有可下载的飞书素材 token"})
        return match.group()
    key = (kind == "whiteboard", token)
    if key not in cache:
        args = ["docs", "+media-download", "--as", "user", "--token", token,
                "--output", f"assets/asset-{len(cache) + 1:03d}",
                "--type", "whiteboard" if key[0] else "media"]
        try:
            payload = call(cli, args, cwd=root)
            saved = Path(payload.get("data", {}).get("saved_path", ""))
            actual = (root / saved).resolve(strict=True)
            if actual.parent != root / "assets" or not actual.is_file():
                raise ValueError("CLI 返回了意外的素材路径")
            cache[key] = actual.relative_to(root).as_posix()
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            cache[key] = None
            issues.append({"kind": kind, "name": name, "reason": str(exc)})
    relative = cache[key]
    if relative is None:
        return match.group()
    image = "!" if kind != "source" else ""
    return f"{image}[{label(name)}]({quote(relative, safe='/')})"


def export(cli, doc, output):
    output = output.absolute()
    if output.exists() or output.is_symlink():
        raise ValueError("导出目录已存在，请指定一个新目录")
    document = fetch(cli, doc)
    output.mkdir(mode=0o700, parents=False)
    root = output.resolve()
    (root / "assets").mkdir(mode=0o700)
    issues = []
    markdown = CODE_OR_TAG.sub(
        partial(replace_media, cli=cli, root=root, refs=document.get("reference_map"),
                cache={}, issues=issues), document["content"]
    )
    if EXTERNAL_IMAGE.search(markdown):
        issues.append({"kind": "external-image", "reason": "外部图片 URL 保留，未下载"})
    (root / "document.md").write_text(markdown, encoding="utf-8")
    (root / "source.json").write_text(
        json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    manifest = {"markdown": "document.md", "assets": sorted(
        path.name for path in (root / "assets").iterdir() if path.is_file()),
        "unresolved": issues, "status": "partial" if issues else "ok"}
    (root / "export.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"directory": str(root), **manifest}, ensure_ascii=False))
    return 3 if issues else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status", help="打印用户登录状态，不输出身份 ID 或凭据")
    for name in ("read", "export"):
        command = commands.add_parser(name)
        command.add_argument("document", type=document_id)
        if name == "export":
            command.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    try:
        cli = find_cli()
        if args.command == "status":
            state = call(cli, ["auth", "status"])
            user = state.get("identities", {}).get("user", {})
            result = {key: user.get(key) for key in
                      ("status", "available", "tokenStatus", "refreshExpiresAt")}
            print(json.dumps({"brand": state.get("brand"), "user": result}, ensure_ascii=False))
            return 0 if user.get("available") else 1
        if args.command == "read":
            print(fetch(cli, args.document)["content"])
            return 0
        return export(cli, args.document, args.out)
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        print(f"飞书读取失败：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
