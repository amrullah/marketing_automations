"""List human prompts typed in this project's Claude Code sessions since a given time.

Usage: python3 -I prompts_since.py <project-dir> <ISO timestamp>
Prints JSON: [{"ts", "session", "text"}], oldest first, noise filtered.
"""
import glob, json, os, re, sys
from datetime import datetime

project, since = sys.argv[1], sys.argv[2]
since_dt = datetime.fromisoformat(since.replace("Z", "+00:00"))
slug = re.sub(r"[^A-Za-z0-9]", "-", os.path.abspath(project))
sess_dir = os.path.expanduser(f"~/.claude/projects/{slug}")
NOISE = re.compile(r"^(yes|no|ok|okay|y|n|go|continue|proceed|thanks?|sure|done|1|2|3)\W*$", re.I)
WORKFLOW_CMDS = {"implement", "spec", "adr", "brainstorm"}
out = []
for f in glob.glob(os.path.join(sess_dir, "*.jsonl")):
    for line in open(f, errors="ignore"):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("type") != "user" or d.get("isSidechain") or d.get("turnOrigin") != "human":
            continue
        ts = datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00"))
        if ts <= since_dt:
            continue
        c = d["message"].get("content")
        if isinstance(c, list):
            c = "\n".join(p.get("text", "") for p in c if p.get("type") == "text")
        c = (c or "").strip()
        m = re.search(r"<command-name>/([\w:-]+)</command-name>", c)
        if m:
            am = re.search(r"<command-args>(.*?)</command-args>", c, re.S)
            name, args = m.group(1), (am.group(1) if am else "").strip()
            if name not in WORKFLOW_CMDS or not args:
                continue
            c = f"/{name} {args}"
        if (not c or c.startswith(("<", "/ ", "[Request interrupted", "Caveat"))
                or "<system-reminder>" in c[:40] or NOISE.match(c) or len(c) < 25):
            continue
        out.append({"ts": d["timestamp"], "session": d["sessionId"][:8], "text": c[:1200]})
out.sort(key=lambda x: x["ts"])
print(json.dumps(out, indent=1))
