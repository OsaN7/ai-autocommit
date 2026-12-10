#!/usr/bin/env python3
"""AI auto-committer (free, local): scans your repos, commits each changed
file separately with an AI-written message from a local Ollama model,
and pushes."""

import argparse
import json
import subprocess
import urllib.request
from pathlib import Path

OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL = "llama3.2:3b"
SKIP_NAMES = {".env", ".DS_Store"}
SKIP_SUFFIXES = {".pem", ".key", ".p12", ".png", ".jpg", ".jpeg", ".gif", ".zip", ".pdf"}
MAX_DIFF_CHARS = 4000


def git(repo, *args):
    result = subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True
    )
    return result.stdout.rstrip("\n"), result.returncode, result.stderr.strip()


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
    prompt = (
        "Write a git commit message for this change. Use conventional "
        "commits style (feat/fix/docs/refactor/chore), max 72 characters, "
        "ONE line only, no quotes, no explanation.\n\n"
        f"File: {path}\n\nChange:\n{diff}"
    )
    payload = json.dumps({
        "model": MODEL,
        "stream": False,
        "options": {"temperature": 0.2, "num_predict": 60},
        "messages": [{"role": "user", "content": prompt}],
    }).encode()
    req = urllib.request.Request(
        OLLAMA_URL, data=payload, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.load(resp)
    msg = data["message"]["content"].strip().splitlines()[0].strip("`\"' ")
    if not msg:
        raise ValueError("empty message")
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
            print(f"  ⚠️  AI unavailable for {path} ({e}); using fallback")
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
