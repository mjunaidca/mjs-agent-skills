#!/usr/bin/env python3
"""Generate offline fixtures shaped like real Hypothesis /api/search responses.

These exist so the skill can be exercised and tested without anyone holding a live
token. Names and group ids are invented; the record shape, permission values and
failure patterns mirror what the live API actually returns.
"""

import json
import pathlib

HERE = pathlib.Path(__file__).parent
GROUP = "Kx9mQr2p"
AUTHOR = "acct:rmoreno@hypothes.is"
SITE = "https://coursebook.riverbend.edu"


def ann(i, user, read, group, doc, text="", tags=None, path="/ch/intro"):
    return {
        "id": f"fx{i:04d}AAAAAAAAAAAAAAAAAA",
        "created": f"2026-07-{(i % 27) + 1:02d}T09:{i % 60:02d}:11.000000+00:00",
        "updated": f"2026-07-{(i % 27) + 1:02d}T09:{i % 60:02d}:11.000000+00:00",
        "user": user,
        "uri": f"{SITE}{path}",
        "text": text,
        "tags": tags or [],
        "group": group,
        "permissions": {
            "read": [read],
            "admin": [user],
            "update": [user],
            "delete": [user],
        },
        "document": {"title": [doc]},
        "target": [{"source": f"{SITE}{path}", "selector": [
            {"type": "TextQuoteSelector", "exact": f"passage {i}"}]}],
        "links": {"incontext": f"https://hyp.is/fx{i:04d}AAAAAAAAAAAAAAAAAA"},
    }


# ---- 1. the classic mismatch, as the AUTHOR sees it -----------------------
# 41 rows: 4 genuinely shared (by students), 37 private to the author.
rows = []
i = 0
for doc, path, n in [("Unit 3: Cell Transport", "/ch/transport", 22),
                     ("Unit 1: Scientific Method", "/ch/method", 12),
                     ("Syllabus", "/syllabus", 3)]:
    for _ in range(n):
        i += 1
        rows.append(ann(i, AUTHOR, AUTHOR, GROUP, doc, path=path))
for who, txt in [("acct:dlin@hypothes.is", "Is osmosis always passive?"),
                 ("acct:dlin@hypothes.is", "confused about the diagram here"),
                 ("acct:pkaur@hypothes.is", "This clarified it, thanks"),
                 ("acct:tobrien@hypothes.is", "typo: 'concnetration'")]:
    i += 1
    rows.append(ann(i, who, f"group:{GROUP}", GROUP, "Unit 3: Cell Transport",
                    text=txt, path="/ch/transport"))
(HERE / "author_view_group.json").write_text(
    json.dumps({"total": len(rows), "rows": rows}, indent=1))

# ---- 2. the same group, as a plain MEMBER sees it ------------------------
member_rows = [r for r in rows if r["permissions"]["read"] != [r["user"]]]
(HERE / "member_view_group.json").write_text(
    json.dumps({"total": len(member_rows), "rows": member_rows}, indent=1))

# ---- 3. the __world__ trap: private annotations in PUBLIC scope ----------
trap = []
for j in range(6):
    trap.append(ann(500 + j, AUTHOR, AUTHOR, "__world__", "Unit 2: Genetics",
                    path="/ch/genetics"))
for j in range(3):
    trap.append(ann(600 + j, AUTHOR, "group:__world__", "__world__",
                    "Unit 2: Genetics", text="note to self: rewrite this section",
                    path="/ch/genetics"))
(HERE / "world_scope_trap.json").write_text(
    json.dumps({"total": len(trap), "rows": trap}, indent=1))

# ---- 4. public leak across a site, many authors --------------------------
leak = []
students = ["acct:dlin@hypothes.is", "acct:pkaur@hypothes.is",
            "acct:tobrien@hypothes.is", "acct:jwmbeki@hypothes.is",
            "acct:sarafi@hypothes.is"]
notes = ["this part is unclear", "wait why does this matter", "good example",
         "ask in office hours", "??", "reread before exam", "matches lecture 4"]
for j in range(14):
    u = students[j % len(students)]
    leak.append(ann(700 + j, u, "group:__world__", "__world__",
                    ["Unit 1: Scientific Method", "Unit 3: Cell Transport",
                     "Lab Safety"][j % 3], text=notes[j % len(notes)],
                    path=["/ch/method", "/ch/transport", "/lab"][j % 3]))
(HERE / "site_public_leak.json").write_text(
    json.dumps({"total": len(leak), "rows": leak}, indent=1))

# ---- 5. group metadata ---------------------------------------------------
(HERE / "group_meta.json").write_text(json.dumps({
    "id": GROUP, "name": "Bio 210 Reading Group", "type": "private",
    "public": False, "scoped": False,
    "links": {"html": f"https://hypothes.is/groups/{GROUP}/bio-210"},
}, indent=1))
(HERE / "group_meta_restricted.json").write_text(json.dumps({
    "id": "Zz44Tt8w", "name": "Open Seminar Notes", "type": "restricted",
    "public": True, "scoped": False,
}, indent=1))

for f in sorted(HERE.glob("*.json")):
    d = json.loads(f.read_text())
    n = d.get("total", "-")
    print(f"{f.name:<32} {n if n != '-' else d.get('type', '')}")
