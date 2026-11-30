#!/usr/bin/env python3
"""Preview or publish one personal skill to the GitHub hub."""

import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


REMOTE = "https://github.com/zjncs/personal-skills.git"
AUTHOR_EMAIL = "162333583+zjncs@users.noreply.github.com"
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
FRONTMATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*(?:\n|\Z)", re.DOTALL)
NAME = re.compile(r"""^name:[ \t]*(['"]?)([a-z0-9-]+)\1[ \t]*$""", re.MULTILINE)
IGNORED = {".DS_Store", "__MACOSX", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}


def git(directory, *args):
    result = subprocess.run(
        ["git", "-C", str(directory), *args],
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
    )
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace").strip() or f"git {args[0]} failed")
    return result.stdout


def source_files(source):
    if source.is_symlink() or not source.is_dir():
        raise ValueError("技能来源必须是实际目录。")
    if not SLUG.fullmatch(source.name) or len(source.name) > 64:
        raise ValueError("技能目录名必须是至多 64 个字符的小写字母、数字和连字符。")

    files = []
    for directory, folders, names in os.walk(source):
        folders[:] = sorted(name for name in folders if name not in IGNORED)
        for name in [*folders, *sorted(set(names) - IGNORED)]:
            path = Path(directory) / name
            relative = path.relative_to(source)
            if path.is_symlink() or name.casefold() == ".git":
                raise ValueError(f"技能目录包含符号链接或嵌套 Git 元数据：{relative}")
            if name == ".env" or name.startswith(".env.") and name not in {
                ".env.example", ".env.sample", ".env.template"
            }:
                raise ValueError(f"技能目录包含本地环境文件：{relative}")
            if path.is_file():
                files.append(relative)
            elif not path.is_dir():
                raise ValueError(f"技能目录包含非常规文件：{relative}")

    entry = Path("SKILL.md")
    if entry not in files:
        raise ValueError("技能目录缺少 SKILL.md。")
    frontmatter = FRONTMATTER.match((source / entry).read_text(encoding="utf-8"))
    name = NAME.search(frontmatter[1]) if frontmatter else None
    if not name or name[2] != source.name:
        raise ValueError("SKILL.md 的 name 必须与目录名一致。")
    return sorted(files)


def sync(source, category, replace, publish, remote=REMOTE):
    source = source.absolute()
    files = source_files(source)
    if category and (not SLUG.fullmatch(category) or len(category) > 64):
        raise ValueError("分类必须是至多 64 个字符的小写字母、数字和连字符。")

    with tempfile.TemporaryDirectory(prefix="personal-skills-sync-") as temporary:
        checkout = Path(temporary) / "hub"
        git(temporary, "-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential",
            "clone", "--quiet", remote, str(checkout))
        hub = checkout / "skills"
        existing = sorted(hub.glob(f"*/{source.name}"))
        if len(existing) > 1:
            raise ValueError(f"仓库中存在多个同名目录：{source.name}")
        if existing and category and existing[0].parent.name != category:
            raise ValueError(f"技能已位于 {existing[0].relative_to(checkout)}。移动分类请在仓库中单独处理。")

        destination = existing[0] if existing else hub / (category or "general") / source.name
        target = destination.relative_to(checkout)
        for ancestor in (hub, destination.parent, destination):
            if ancestor.is_symlink() or (ancestor.exists() and not ancestor.is_dir()):
                raise ValueError(f"仓库路径必须是实际目录：{ancestor.relative_to(checkout)}")

        if existing:
            shutil.rmtree(destination)
        for item in files:
            output = destination / item
            output.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source / item, output)

        git(checkout, "add", "--all", "--", target.as_posix())
        indexed = git(checkout, "ls-files", "-z", "--", target.as_posix()).split(b"\0")
        expected = {os.fsencode(target / item) for item in files}
        if set(indexed) - {b""} != expected:
            raise ValueError("有技能文件未能进入 Git 索引，请检查仓库及全局的 Git 忽略规则。")

        diff = git(checkout, "diff", "--cached", "--name-status", "--", target.as_posix()).decode()
        if not diff:
            print(f"已同步，内容一致：{target}")
            return
        print(diff.rstrip(), flush=True)
        if existing and not replace:
            raise ValueError(f"仓库同名技能内容不同：{target}。更新该技能时使用 --replace。")
        if not publish:
            return

        git(checkout, "-c", "user.name=zjncs", "-c", f"user.email={AUTHOR_EMAIL}",
            "commit", "--quiet", "-m", f"Sync skill: {source.name}")
        git(checkout, "-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential",
            "push", "origin", "HEAD")
        revision = git(checkout, "rev-parse", "HEAD").decode().strip()
        print(f"已推送：https://github.com/zjncs/personal-skills/tree/{revision}/{target}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="待同步的技能目录")
    parser.add_argument("--category", help="仓库分类")
    parser.add_argument("--replace", action="store_true", help="更新仓库中已有的同名技能")
    parser.add_argument("--publish", action="store_true", help="提交并推送变更，默认只预览")
    args = parser.parse_args()
    try:
        sync(args.source, args.category, args.replace, args.publish)
    except (OSError, RuntimeError, ValueError) as error:
        parser.exit(1, f"同步失败：{error}\n")


if __name__ == "__main__":
    main()
