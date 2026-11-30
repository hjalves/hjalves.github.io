#!/usr/bin/env python3
"""Fetch all non-archived repos owned by the token's user and write site/data.json.

Needs DASHBOARD_TOKEN: a fine-grained personal access token with access to
"All repositories" and read-only "Contents" + "Metadata" permissions.
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

API = "https://api.github.com"
TOKEN = os.environ.get("DASHBOARD_TOKEN")
OUT = os.environ.get("OUT", "site/data.json")

QUERY = """
query($cursor: String) {
  viewer {
    login
    repositories(first: 100, after: $cursor, ownerAffiliations: OWNER,
                 orderBy: {field: PUSHED_AT, direction: DESC}) {
      pageInfo { hasNextPage endCursor }
      nodes {
        name url description isArchived isFork isPrivate pushedAt stargazerCount
        primaryLanguage { name color }
        issues(states: OPEN) { totalCount }
        latestRelease { tagName publishedAt url }
        defaultBranchRef {
          name
          target { ... on Commit { committedDate messageHeadline url } }
        }
      }
    }
  }
}
"""


def request(url, body=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None)
    req.add_header("Authorization", f"Bearer {TOKEN}")
    req.add_header("Accept", "application/vnd.github+json")
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.load(resp)


def graphql(variables):
    data = request(f"{API}/graphql", {"query": QUERY, "variables": variables})
    errors = data.get("errors") or []
    # Fields the token may not read (e.g. issues without the Issues permission)
    # come back as null with a FORBIDDEN error; keep going with partial data.
    fatal = [e for e in errors if e.get("type") != "FORBIDDEN"]
    if fatal or not data.get("data"):
        sys.exit(f"GraphQL errors: {errors}")
    if errors:
        print(f"Note: {len(errors)} field(s) not readable with this token; shown as empty.")
    return data["data"]


def commits_since_release(login, repo, tag, branch):
    q = urllib.parse.quote
    try:
        cmp = request(f"{API}/repos/{login}/{q(repo)}/compare/{q(tag)}...{q(branch)}")
        return cmp.get("ahead_by")
    except urllib.error.HTTPError:
        return None


def main():
    if not TOKEN:
        sys.exit("DASHBOARD_TOKEN is not set (see README.md).")

    repos, cursor, login = [], None, None
    while True:
        viewer = graphql({"cursor": cursor})["viewer"]
        login = viewer["login"]
        page = viewer["repositories"]
        repos += page["nodes"]
        if not page["pageInfo"]["hasNextPage"]:
            break
        cursor = page["pageInfo"]["endCursor"]

    out = []
    for r in repos:
        if r["isArchived"]:
            continue
        branch = r["defaultBranchRef"] or {}
        commit = branch.get("target") or {}
        rel = r["latestRelease"]
        out.append({
            "name": r["name"],
            "url": r["url"],
            "description": r["description"],
            "fork": r["isFork"],
            "private": r["isPrivate"],
            "stars": r["stargazerCount"],
            "openIssues": (r["issues"] or {}).get("totalCount"),
            "language": (r["primaryLanguage"] or {}).get("name"),
            "languageColor": (r["primaryLanguage"] or {}).get("color"),
            "lastCommit": commit.get("committedDate"),
            "lastCommitMessage": commit.get("messageHeadline"),
            "lastCommitUrl": commit.get("url"),
            "release": rel and {
                "tag": rel["tagName"],
                "date": rel["publishedAt"],
                "url": rel["url"],
                "commitsSince": commits_since_release(login, r["name"], rel["tagName"], branch["name"])
                if branch else None,
            },
        })

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump({
            "user": login,
            "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "repos": out,
        }, f, indent=1)
    print(f"Wrote {len(out)} repos to {OUT}")


if __name__ == "__main__":
    main()
