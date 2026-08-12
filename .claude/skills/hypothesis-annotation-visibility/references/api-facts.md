# Verified Hypothesis API behaviors

Everything here was confirmed against the live `hypothes.is` API with two separate
accounts. Three items contradict advice that circulates widely, including some of
Hypothesis's own help pages. Where that happens it is called out, because acting on the
folklore leads to unnecessary work or a wrong answer to the user.

## Contents

- [1. Bare highlights can be shared to a group](#1-bare-highlights-can-be-shared-to-a-group)
- [2. A partial permissions PATCH merges](#2-a-partial-permissions-patch-merges)
- [3. Writes are author-only, and fail with 404](#3-writes-are-author-only-and-fail-with-404)
- [4. `total` is identity-scoped](#4-total-is-identity-scoped)
- [5. `group` and `permissions.read` are independent](#5-group-and-permissionsread-are-independent)
- [6. Group types](#6-group-types)
- [7. Pagination](#7-pagination)
- [8. Rate limiting](#8-rate-limiting)

---

## 1. Bare highlights can be shared to a group

**Folklore:** a highlight (no text, no tags) is permanently private and can never be seen
by group members; to share it you must add a tag or type a character into it.

**Actual behavior:** false. An annotation with `text: ""` and `tags: []` accepts a group
read permission, stays text-less, and is then returned by the API to other members of that
group — by direct `GET /annotations/<id>` and in ordinary `GET /search?group=<id>`.

Verified by converting one account's bare highlight and fetching it with a second account
holding no special role:

```
author  : acct:author@hypothes.is
text    : ''
tags    : []
read    : ['group:AbCd1234']
→ fetched successfully by a plain member of AbCd1234
```

What the folklore is really describing: the *client* always creates highlights with
`permissions.read` set to the author, whichever group is selected. That's a property of how
they're made, not of what they are. Change the permission and the object behaves like any
other annotation.

**The prescribed workaround does not even work.** "Add a tag or a comment to each highlight
to share it" fails on its own terms: `text`/`tags` and `permissions.read` are unconnected
fields. Typing a comment into 150 highlights leaves all 150 private, because nothing in that
action touches the permission. The advice costs an hour and fixes nothing — worth saying
plainly to anyone who arrives believing it, since they are usually bracing for the hour.

**Consequence:** no `--tag-highlights` workaround is needed, and nobody should be told to
retype 150 highlights by hand.

**Where the folklore comes from:** the Highlight button in the client always writes
`permissions.read: [author]`, whatever group is selected. That is a default at creation
time, not a property of the object. Stated precisely: *highlights are created private; they
do not stay private by nature.*

## 2. A partial permissions PATCH merges

`PATCH /api/annotations/<id>` with only the `read` key preserves `admin`, `update` and
`delete` untouched:

```
before {"read":["acct:a@h.is"],"admin":["acct:a@h.is"],"update":["acct:a@h.is"],"delete":["acct:a@h.is"]}
body   {"permissions":{"read":["group:AbCd1234"]}}
after  {"read":["group:AbCd1234"],"admin":["acct:a@h.is"],"update":["acct:a@h.is"],"delete":["acct:a@h.is"]}
```

`text` and `tags` also survive unchanged. Sending the full permissions object is
unnecessary, and sending a partial one is safe — worth verifying on a single record before
any batch, but the fear that it strips the other keys is unfounded.

## 3. Writes are author-only, and fail with 404

Only the authoring account can `PATCH` or `DELETE` an annotation. Every other token gets:

```
HTTP 404
{"status":"failure","reason":"Either the resource you requested doesn't exist,
 or you are not currently authorized to see it."}
```

Note **404, not 403** — the API deliberately does not confirm the record exists. Group
**owners and moderators get the same 404**; ownership governs the group, not other people's
annotations.

Verified by patching another account's already-group-visible annotation to the value it
already held, so a success would have been a harmless no-op. It 404s.

**Consequence:** when the person reporting the problem is not the author, they cannot fix
it. Say so directly rather than looking for a workaround, and don't ask them to obtain
someone else's token.

## 4. `total` is identity-scoped

The `total` in a search response counts what *the requesting token* may read, not what
exists. Two members querying the same group with the same parameters legitimately get
different totals and no error. This is the source of nearly every "the integration is
broken" report.

## 5. `group` and `permissions.read` are independent

`group` records which group was selected at write time. `permissions.read` is the access
check. Neither constrains the other, which produces four states:

| `group` | `permissions.read` | Meaning |
|---|---|---|
| `AbCd1234` | `["acct:author@…"]` | in the group, invisible to it |
| `AbCd1234` | `["group:AbCd1234"]` | working normally |
| `__world__` | `["group:__world__"]` | on the public web |
| `__world__` | `["acct:author@…"]` | private, but "sharing" it publishes it |

A private annotation still carries its group id, so it matches `?group=<id>` and inflates
the author's own count. That is the illusion.

The fourth row is the dangerous one. Always read `group` before changing `read`.

## 5b. Moving an annotation between groups — UNVERIFIED

Changing `permissions.read` changes who may read an annotation. It does **not** obviously
change the annotation's `group`, and whether `group` can be updated at all is not settled:

- The OpenAPI spec (`docs/_extra/api-reference/hypothesis-v1.yaml` in `hypothesis/h`)
  documents `PATCH /annotations/{id}` with no request-body schema, and the annotation
  schema does not mark `group` as read-only. So the spec neither permits nor forbids it.
- This has not been tested against the live API.

Treat it as unknown rather than assuming either way. It matters most for an annotation
scoped to `__world__` that someone wants moved into a group — the fix there is a scope
change, not just a permission change.

Safe procedure until someone verifies it:

1. **To un-publish**, set `read` back to `["acct:<author>"]`. This works, needs no group,
   and is immediately reversible. Do this first if anything is exposed.
2. **To actually move it into a group**, PATCH `group` on one annotation and re-`GET` it.
   If `group` came back changed, batch it. If not, the path is create-in-target-group then
   delete the original — which changes annotation IDs and drops any replies, so confirm
   with the author before doing it at scale.

Do not tell a user that a `read` change alone relocates an annotation out of `__world__`.
If it doesn't, the annotation is still sitting in the public scope with a group permission
on it, which is a confusing state nobody intended.

## 6. Group types

`GET /api/groups/<id>` returns `type`, and the URL looks identical for all of them:

| `type` | Read | Write |
|---|---|---|
| `private` | members only | members only |
| `restricted` | **anyone with the link** | members only |
| `open` | anyone | anyone |

Check this before telling anyone that sharing to a group is safe. In a `restricted` group,
"share to the group" effectively means "share to the internet". A logged-out browser window
on the group URL is a quick second confirmation.

Also returned: `scoped` (whether the group is restricted to particular URLs).

## 7. Pagination

`GET /api/search` returns at most 200 rows. Page with `search_after`, passing the last row's
`created` value — which requires `sort=created&order=asc`, or the cursor and the ordering
disagree and rows are silently skipped.

`GET /api/groups/<id>/members` returns the full member list including `roles`, and works for
ordinary members. Useful for resolving a display name to a `userid`.

## 8. Rate limiting

A 0.2s pause between writes is sufficient in practice; ~150 updates take about a minute.
There is no bulk endpoint — permission changes are one PATCH per annotation, whether driven
by a script or by the pencil icon in the sidebar.

---

## Reproducing these checks

```bash
export HYP_TOKEN="..."

curl -s -H "Authorization: Bearer $HYP_TOKEN" https://hypothes.is/api/profile
curl -s -H "Authorization: Bearer $HYP_TOKEN" https://hypothes.is/api/groups/<GID>
curl -s -H "Authorization: Bearer $HYP_TOKEN" \
  "https://hypothes.is/api/search?group=<GID>&limit=200"
```

The decisive test always needs **two** identities: an author sees their own private
annotations unconditionally, so a single token can never prove that a fix is visible to
anyone else. `hyp_audit.py compare` automates the diff.
