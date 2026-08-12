#!/usr/bin/env python3
"""
Move your own "Only Me" Hypothesis annotations into a group. Reversibly.

RUN AS THE AUTHOR. The API permits an annotation to be updated only by the account
that wrote it; every other token gets HTTP 404 -- group owners and moderators
included. There is no way to fix somebody else's annotations for them.

This never makes anything public. It writes `group:<id>` and refuses `__world__`.
Group visibility means that group's members; public means the open internet. They
are one string apart and only one of them is ever written here.

Every --apply run backs up the complete, unmodified records BEFORE touching
anything, so any batch is one command from being undone.

    export HYP_TOKEN="..."          # https://hypothes.is/account/developer

    python hyp_share.py --group Kx9mQr2p                       # dry run
    python hyp_share.py --group Kx9mQr2p --apply --one         # convert one
    python hyp_share.py --group Kx9mQr2p --apply --highlights  # bare highlights only
    python hyp_share.py --group Kx9mQr2p --apply               # all private
    python hyp_share.py --revert backups/Kx9mQr2p-152.jsonl    # undo

Stdlib only -- no pip install required.
"""

import argparse
import json
import os
import pathlib
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://hypothes.is/api"
BACKUP_DIR = pathlib.Path.cwd() / "backups"


def token_from_env():
    t = os.environ.get("HYP_TOKEN")
    if not t:
        raise SystemExit('Set HYP_TOKEN first (never hardcode it):\n'
                         '  export HYP_TOKEN="..."   # https://hypothes.is/account/developer')
    return t


def request(method, path, token, params=None, body=None):
    url = f"{API}{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "Content-Type": "application/json",
    })
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def search_all(token, group, user):
    rows, after = [], None
    while True:
        q = {"group": group, "user": user, "limit": 200,
             "sort": "created", "order": "asc"}
        if after:
            q["search_after"] = after
        batch = request("GET", "/search", token, params=q).get("rows", [])
        if not batch:
            break
        rows.extend(batch)
        after = batch[-1]["created"]
        if len(batch) < 200:
            break
    return rows


def is_private(a):
    return a.get("permissions", {}).get("read", []) == [a["user"]]


def is_bare_highlight(a):
    """No text and no tags. Verified against the live API: such an annotation
    accepts a group read permission, stays text-less, and is then served to other
    members. The frequently-repeated claim that highlights cannot be shared
    describes how the client creates them, not a property of the stored object."""
    return not (a.get("text") or "").strip() and not a.get("tags")


def title(a):
    return (a.get("document", {}).get("title") or ["untitled"])[0]


def set_read(token, aid, read):
    """PATCH only permissions.read.

    Verified: a partial permissions object MERGES. admin, update and delete are
    preserved untouched, so there is no need to send the full object -- and no
    risk that sending a partial one strips the rest.
    """
    return request("PATCH", f"/annotations/{aid}", token,
                   body={"permissions": {"read": read}})


def run_batch(token, items, read_for, verb):
    ok, failed = 0, []
    for a in items:
        try:
            set_read(token, a["id"], read_for(a))
            ok += 1
        except urllib.error.HTTPError as e:
            failed.append(a["id"])
            hint = "  (not yours — only the author can write)" if e.code == 404 else ""
            print(f"  failed {a['id']}: HTTP {e.code}{hint}")
        time.sleep(0.2)          # stay under the rate limit
    print(f"\n{verb} {ok}/{len(items)}." + (f" {len(failed)} failed." if failed else ""))
    return ok


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--group", help="target group id")
    p.add_argument("--apply", action="store_true", help="actually write changes")
    p.add_argument("--one", action="store_true", help="convert a single annotation, to verify")
    p.add_argument("--highlights", action="store_true",
                   help="only text-less highlights; leaves written notes private")
    p.add_argument("--text-only", action="store_true",
                   help="only annotations carrying text or tags")
    p.add_argument("--revert", metavar="BACKUP.jsonl", help="restore permissions from a backup")
    p.add_argument("--stamp", help="backup filename stamp")
    args = p.parse_args()

    token = token_from_env()
    me = request("GET", "/profile", token).get("userid")
    if not me:
        raise SystemExit("Token is not authenticated.")
    print(f"acting as : {me}")

    # ------------------------------------------------------------ revert
    if args.revert:
        records = [json.loads(l) for l in open(args.revert, encoding="utf-8") if l.strip()]
        print(f"Restoring {len(records)} annotation(s) from {args.revert}\n")
        run_batch(token, records, lambda a: a["permissions"]["read"], "Restored")
        return

    if not args.group:
        raise SystemExit("--group is required (or use --revert).")
    if args.group == "__world__":
        raise SystemExit("Refusing: __world__ is the public web, not a group. "
                         "No visibility problem is solved by publishing.")
    print(f"group     : {args.group}\n")

    # ------------------------------------------------------------ survey
    rows = search_all(token, args.group, me.split(":", 1)[-1].split("@")[0])
    rows = [a for a in rows if a["user"] == me]
    private = [a for a in rows if is_private(a)]
    bare = [a for a in private if is_bare_highlight(a)]
    texted = [a for a in private if not is_bare_highlight(a)]

    print(f"your annotations in this group : {len(rows)}")
    print(f"  already visible to the group : {len(rows) - len(private)}")
    print(f"  private to you               : {len(private)}")
    print(f"    text-less highlights       : {len(bare)}")
    print(f"    carrying text or tags      : {len(texted)}")

    if private:
        by_doc = {}
        for a in private:
            by_doc[title(a)] = by_doc.get(title(a), 0) + 1
        print("\nprivate, by document:")
        for t, n in sorted(by_doc.items(), key=lambda kv: -kv[1]):
            print(f"  {n:>4}  {t[:70]}")

    trap = [a for a in private if a.get("group") == "__world__"]
    if trap:
        raise SystemExit(f"\nRefusing: {len(trap)} of these are scoped to __world__. "
                         "Converting them would publish them. Handle those separately.")

    if texted:
        print("\nThese carry written text. Read them before sharing — notes written")
        print("privately on your own draft are often not meant for an audience:")
        for a in texted[:15]:
            print(f"  - {(a.get('text') or '')[:88]!r}")
        if len(texted) > 15:
            print(f"  ... and {len(texted) - 15} more")

    # ------------------------------------------------------------ select
    targets = bare if args.highlights else texted if args.text_only else private
    if args.one:
        targets = targets[:1]

    if not args.apply:
        print(f"\nDry run — nothing written. {len(targets)} would be converted.")
        print("Add --apply --one to convert a single one and verify it first.")
        return
    if not targets:
        print("\nNothing to convert.")
        return

    # ------------------------------------------------------- backup, write
    BACKUP_DIR.mkdir(exist_ok=True)
    path = BACKUP_DIR / f"{args.stamp or f'{args.group}-{len(targets)}'}.jsonl"
    with path.open("w", encoding="utf-8") as fh:
        for a in targets:
            fh.write(json.dumps(a, ensure_ascii=False) + "\n")
    print(f"\nBacked up {len(targets)} record(s) to {path}")
    print(f"Converting {len(targets)} to group:{args.group} ...")

    ok = run_batch(token, targets, lambda a: [f"group:{args.group}"], "Converted")
    print(f"Undo this batch:\n  python {pathlib.Path(__file__).name} --revert {path}")
    if ok:
        print(f"\nVerify in context:\n  {targets[0]['links']['incontext']}")
        print("Then confirm cross-account:  hyp_audit.py compare " + args.group)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
