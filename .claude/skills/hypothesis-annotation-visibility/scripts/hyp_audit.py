#!/usr/bin/env python3
"""
Read-only audit of Hypothesis annotation visibility.

Nothing in this file writes. Run it before proposing any change -- the numbers it
produces are what turn "the integration is broken" into a specific, provable claim
about permissions, and they prevent the two mistakes that actually cause harm:
publishing something, and touching another person's data.

Tokens are read from the environment and never printed:
    export HYP_TOKEN="..."          # https://hypothes.is/account/developer
    export HYP_TOKEN_B="..."        # optional second identity, for `compare`

    python hyp_audit.py whoami
    python hyp_audit.py group Kx9mQr2p
    python hyp_audit.py group Kx9mQr2p --show-text
    python hyp_audit.py site coursebook.example.edu
    python hyp_audit.py mine
    python hyp_audit.py compare Kx9mQr2p

Stdlib only -- no pip install required.
"""

import argparse
import collections
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

API = "https://hypothes.is/api"


# ---------------------------------------------------------------- transport

def call(path, token, params=None):
    url = f"{API}{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:300]
        raise SystemExit(f"HTTP {e.code} on {path}\n{body}")


def token_from_env(var="HYP_TOKEN"):
    t = os.environ.get(var)
    if not t:
        raise SystemExit(
            f"Set {var} first (never hardcode it):\n"
            f'  export {var}="..."   # https://hypothes.is/account/developer')
    return t


def profile(token):
    p = call("/profile", token)
    if not p.get("userid"):
        raise SystemExit("Token is not authenticated. Reissue at "
                         "https://hypothes.is/account/developer")
    return p


def search_all(token, **params):
    """Paginate the whole result set.

    search_after walks `created`, which only gives a stable ordering when the sort
    key matches -- hence sort=created&order=asc pinned here rather than exposed.
    """
    rows, after = [], None
    while True:
        q = dict(params, limit=200, sort="created", order="asc")
        if after:
            q["search_after"] = after
        batch = call("/search", token, q).get("rows", [])
        if not batch:
            break
        rows.extend(batch)
        after = batch[-1]["created"]
        if len(batch) < 200:
            break
    return rows


# ---------------------------------------------------------------- classify

def read_perm(a):
    r = a.get("permissions", {}).get("read", [])
    return r[0] if r else "?"


def is_private(a):
    """Read permission names a single account rather than any group."""
    return a.get("permissions", {}).get("read", []) == [a["user"]]


def is_public(a):
    return read_perm(a) == "group:__world__"


def is_bare_highlight(a):
    """No text, no tags. Hypothesis calls this a highlight rather than an
    annotation. Contrary to common advice it CAN be shared to a group as-is --
    see references/api-facts.md."""
    return not (a.get("text") or "").strip() and not a.get("tags")


def state(a):
    """The four-way combination of scope and read permission. The last one is the
    trap: sharing an annotation whose group is __world__ publishes it."""
    world_scope = a.get("group") == "__world__"
    if is_private(a):
        return "PRIVATE-IN-PUBLIC-SCOPE" if world_scope else "private"
    return "public" if is_public(a) else "group-visible"


def title(a):
    return (a.get("document", {}).get("title") or ["untitled"])[0]


def short(userid):
    return userid.split(":", 1)[-1].split("@")[0]


# ---------------------------------------------------------------- reporting

def table(counter, indent="  "):
    if not counter:
        print(f"{indent}(none)")
        return
    width = max(len(str(v)) for v in counter.values())
    for k, v in counter.most_common():
        print(f"{indent}{v:>{width}}  {k}")


def breakdown(rows, label, show_text=False):
    print(f"\n{label}: {len(rows)} annotation(s) this token can see")
    if not rows:
        return

    states = collections.Counter(state(a) for a in rows)
    print("\nby state:")
    table(states)

    print("\nby author:")
    table(collections.Counter(short(a["user"]) for a in rows))

    print("\nby document:")
    table(collections.Counter(title(a)[:62] for a in rows))

    private = [a for a in rows if is_private(a)]
    if not private:
        print("\nNo private annotations visible to this token.")
        return

    bare = [a for a in private if is_bare_highlight(a)]
    texted = [a for a in private if not is_bare_highlight(a)]
    print(f"\nprivate to their author  : {len(private)}")
    print(f"  text-less highlights   : {len(bare)}   (no opinion attached; low-stakes to share)")
    print(f"  carrying text or tags  : {len(texted)}   (written notes; author decides)")

    trap = [a for a in private if a.get("group") == "__world__"]
    if trap:
        print(f"\n!! {len(trap)} private annotation(s) are scoped to __world__.")
        print("   Sharing these publishes them to the open web. Do not batch-convert them.")

    if texted:
        print("\nwritten notes among the private set — read before sharing:")
        for a in texted[:15]:
            print(f"  - [{short(a['user'])}] {(a.get('text') or '')[:88]!r}")
        if len(texted) > 15:
            print(f"  ... and {len(texted) - 15} more (--show-text for all)")
        if show_text:
            print()
            for a in texted:
                print(f"  {a['id']}  [{short(a['user'])}]  {(a.get('text') or '')!r}")


# ---------------------------------------------------------------- commands

def cmd_whoami(args):
    p = profile(token_from_env())
    print("userid :", p["userid"])
    print("name   :", (p.get("user_info") or {}).get("display_name") or "-")
    print("\ngroups this token belongs to:")
    for g in p.get("groups", []):
        print(f"  {g['id']:<12} {g['name']}")
    print("\nThis token can only ever modify annotations authored by "
          f"{p['userid']}.\nAnything else returns HTTP 404.")


def cmd_group(args):
    token = token_from_env()
    me = profile(token)["userid"]
    rows = search_all(token, group=args.group)
    try:
        g = call(f"/groups/{args.group}", token)
        print(f"group  : {g.get('name')}  ({args.group})")
        print(f"type   : {g.get('type')}   "
              f"{'-- members only' if g.get('type') == 'private' else '-- WORLD-READABLE, check before sharing'}")
    except SystemExit:
        print(f"group  : {args.group}")
    print(f"as     : {me}")

    try:
        members = call(f"/groups/{args.group}/members", token)
        owners = [short(m["userid"]) for m in members if "owner" in m.get("roles", [])]
        print(f"members: {len(members)}" + (f"   owner: {', '.join(owners)}" if owners else ""))
    except SystemExit:
        pass

    breakdown(rows, "visible in this group", args.show_text)

    private = [a for a in rows if is_private(a)]
    if private:
        mine = [a for a in private if a["user"] == me]
        print(f"\n{len(mine)} of the private ones are yours, so you can fix those.")
        others = sorted({short(a["user"]) for a in private if a["user"] != me})
        if others:
            print(f"The other {len(private) - len(mine)} belong to {', '.join(others)} — "
                  "only they can change those.")
    else:
        print("\nNothing is private to its author here. If someone still reports missing")
        print("annotations, compare against their token — what you cannot see, you cannot")
        print("count, and their private ones are invisible to this audit by definition.")


def cmd_site(args):
    token = token_from_env()
    pattern = args.site if "*" in args.site else f"https://{args.site.rstrip('/')}/*"
    rows = search_all(token, wildcard_uri=pattern, group="__world__")
    print(f"public (__world__) annotations matching {pattern}")
    if not rows:
        print("\nNone. Nothing is leaking to the open web on this site.")
        return
    pub = [a for a in rows if is_public(a)]
    print(f"\n{len(pub)} are readable by anyone on the internet:")
    table(collections.Counter(short(a["user"]) for a in pub))
    print("\nby document:")
    table(collections.Counter(title(a)[:62] for a in pub))
    print("\nEach author must fix their own — a group owner cannot do it for them.")
    print("Usual cause: the scope selector was left on Public instead of the group.")


def cmd_mine(args):
    token = token_from_env()
    me = profile(token)["userid"]
    rows = search_all(token, user=short(me))
    print(f"everything authored by {me}")
    by_scope = collections.defaultdict(list)
    for a in rows:
        by_scope[a.get("group", "?")].append(a)
    for gid, items in sorted(by_scope.items(), key=lambda kv: -len(kv[1])):
        priv = sum(1 for a in items if is_private(a))
        flag = "  << public scope" if gid == "__world__" else ""
        print(f"\n  scope {gid:<12} {len(items):>4} total, {priv:>4} private{flag}")
    breakdown(rows, "\ntotals", args.show_text)


def cmd_compare(args):
    a_tok = token_from_env("HYP_TOKEN")
    b_tok = token_from_env("HYP_TOKEN_B")
    a_id, b_id = profile(a_tok)["userid"], profile(b_tok)["userid"]
    if a_id == b_id:
        raise SystemExit("Both tokens are the same identity — nothing to compare.")

    a_rows = {x["id"]: x for x in search_all(a_tok, group=args.group)}
    b_rows = {x["id"]: x for x in search_all(b_tok, group=args.group)}

    print(f"group {args.group}\n")
    print(f"  {short(a_id):<20} sees {len(a_rows)}")
    print(f"  {short(b_id):<20} sees {len(b_rows)}")

    if len(a_rows) == len(b_rows) and set(a_rows) == set(b_rows):
        print("\nIdentical. Visibility is not the problem here.")
        return

    for name, only, src in (
        (short(a_id), set(a_rows) - set(b_rows), a_rows),
        (short(b_id), set(b_rows) - set(a_rows), b_rows),
    ):
        if not only:
            continue
        print(f"\n{len(only)} visible ONLY to {name}:")
        rows = [src[i] for i in only]
        print("  by author :", dict(collections.Counter(short(r["user"]) for r in rows)))
        print("  by perm   :", dict(collections.Counter(read_perm(r) for r in rows)))
        print("  by doc    :")
        table(collections.Counter(title(r)[:58] for r in rows), indent="    ")

    print("\nThat difference is the bug, as data. A permission split falls along author")
    print("and document lines; a cache or membership fault cannot produce that shape.")


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("whoami", help="identify the token and its groups")

    g = sub.add_parser("group", help="audit one group")
    g.add_argument("group")
    g.add_argument("--show-text", action="store_true", help="print every written note in full")

    s = sub.add_parser("site", help="find public annotations on a site")
    s.add_argument("site", help="coursebook.example.edu, or a full wildcard_uri pattern")

    m = sub.add_parser("mine", help="everything this token authored, by scope")
    m.add_argument("--show-text", action="store_true")

    c = sub.add_parser("compare", help="diff what two identities can see (needs HYP_TOKEN_B)")
    c.add_argument("group")

    args = p.parse_args()
    {"whoami": cmd_whoami, "group": cmd_group, "site": cmd_site,
     "mine": cmd_mine, "compare": cmd_compare}[args.cmd](args)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
