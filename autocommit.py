#!/usr/bin/env python3
"""AI auto-committer: scans your repos, commits each changed file
separately with an AI-written message, and pushes."""

import argparse
import subprocess
from pathlib import Path

import anthropic

MODEL = "claude-sonnet-5-5"
SKIP_NAMES = {".env", ".DS_Store"}
SKIP_SUFFIXES = {".pem", ".key", ".p12", ".png", ".jpg", ".jpeg", ".gif", ".zip", ".pdf"}
MAX_DIFF_CHARS = 6000

client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY


def git(repo, *args):
    result = subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True
    )
    return result.stdout.strip(), result.returncode, result.stderr.strip()


def find_repos(root):
    root = Path(root).expanduser()
    repos = sorted(p.parent for p in root.glob("*/.git"))
    if (root / ".git").exists():
        repos.append(root)
    return repos


def changed_files(repo):
    out, _, _ = git(repo, "status", "--porcelain", "-uall")
    files = []
    for line in out.splitlines():
        status, path = line[:2], line[3:].strip().strip('"')
        if " -> " in path:  # rename
            path = path.split(" -> ")[1]
        files.append((status, path))
    return files


def should_skip(path):
    p = Path(path)
    return p.name in SKIP_NAMES or p.suffix.lower() in SKIP_SUFFIXES


def get_diff(repo, status, path):
    if status.strip() == "??":
        try:
            return (Path(repo) / path).read_text(errors="ignore")[:MAX_DIFF_CHARS]
        except Exception:
            return ""
    out, _, _ = git(repo, "diff", "HEAD", "--", path)
    return out[:MAX_DIFF_CHARS]


def make_message(path, diff):
    resp = client.messages.create(
        model=MODEL,
        max_tokens=100,
        messages=[{
            "role": "user",
            "content": (
                "Write a git commit message for this change. Use conventional "
                "commits style (feat/fix/docs/refactor/chore), max 72 chars, "
                "one line, no quotes, no explanation.\n\n"
                f"File: {path}\n\nChange:\n{diff}"
            ),
        }],
    )
    msg = resp.content[0].text.strip().splitlines()[0]
    return msg[:72]


def process_repo(repo, dry_run, push):
    files = [(s, p) for s, p in changed_files(repo) if not should_skip(p)]
    if not files:
        print(f"\n📁 {repo.name}: nothing to commit")
        return 0
    print(f"\n📁 {repo.name}: {len(files)} changed file(s)")
    count = 0
    for status, path in files:
        diff = get_diff(repo, status, path)
        if not diff.strip():
            continue
        try:
            msg = make_message(path, diff)
        except Exception as e:
            print(f"  ⚠️  AI failed for {path}: {e}")
            msg = f"chore: update {Path(path).name}"
        print(f"  ✓ {path} → {msg}")
        if not dry_run:
            git(repo, "add", "--", path)
            _, code, err = git(repo, "commit", "-m", msg)
            if code != 0:
                print(f"  ⚠️  commit failed: {err}")
                continue
        count += 1
    if push and not dry_run and count:
        _, code, err = git(repo, "push")
        if code != 0:
            _, code, err = git(repo, "push", "-u", "origin", "HEAD")
        print("  🚀 pushed" if code == 0 else f"  ⚠️  push failed: {err}")
    return count


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="~/Projects", help="folder containing your repos")
    ap.add_argument("--dry-run", action="store_true", help="preview without committing")
    ap.add_argument("--no-push", action="store_true")
    args = ap.parse_args()

    repos = find_repos(args.root)
    print(f"Found {len(repos)} repo(s) in {args.root}")
    total = sum(process_repo(r, args.dry_run, not args.no_push) for r in repos)
    print(f"\nDone. {total} commit(s){' (dry run)' if args.dry_run else ''}.")


if __name__ == "__main__":
    main()
