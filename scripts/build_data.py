#!/usr/bin/env python3
"""Fetch all repos owned by the token's user and write site/data.json.

Needs DASHBOARD_TOKEN: a fine-grained personal access token with access to
"All repositories" and read-only "Contents" + "Metadata" permissions.
"""
import json
import os
import sys
import time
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
    repositories(first: 25, after: $cursor, ownerAffiliations: OWNER,
                 orderBy: {field: PUSHED_AT, direction: DESC}) {
      pageInfo { hasNextPage endCursor }
      nodes {
        name url description isArchived isFork isPrivate pushedAt stargazerCount
        primaryLanguage { name color }
        latestRelease { tagName publishedAt url }
        defaultBranchRef {
          name
          target { ... on Commit { committedDate messageHeadline url history { totalCount } } }
        }
      }
    }
  }
}
"""


# GitHub answers 502 when a GraphQL query runs past its ~10 s limit, and
# occasionally 503/504 under load. Pages of 25 repos stay well under the limit;
# the retries cover the odd slow or dropped response.
RETRY_STATUS = {502, 503, 504}
RETRY_DELAYS = [5, 15, 30]


def request(url, body=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None)
    req.add_header("Authorization", f"Bearer {TOKEN}")
    req.add_header("Accept", "application/vnd.github+json")
    for delay in RETRY_DELAYS + [None]:
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.load(resp)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            transient = not isinstance(e, urllib.error.HTTPError) or e.code in RETRY_STATUS
            if delay is None or not transient:
                raise
            print(f"{url}: {e}; retrying in {delay}s", file=sys.stderr)
            time.sleep(delay)


def graphql(variables):
    data = request(f"{API}/graphql", {"query": QUERY, "variables": variables})
    # Fail loudly: a field the token cannot read nulls out the whole repo
    # node, which would otherwise silently drop repos from the page.
    if "errors" in data:
        sys.exit(f"GraphQL errors: {data['errors']}")
    return data["data"]


def commits_since_release(login, repo, tag, branch):
    q = urllib.parse.quote
    try:
        cmp = request(f"{API}/repos/{login}/{q(repo)}/compare/{q(tag)}...{q(branch)}")
        return cmp.get("ahead_by")
    except (urllib.error.URLError, TimeoutError, ConnectionError):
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
        branch = r["defaultBranchRef"] or {}
        commit = branch.get("target") or {}
        rel = r["latestRelease"]
        out.append({
            "name": r["name"],
            "url": r["url"],
            "description": r["description"],
            "fork": r["isFork"],
            "archived": r["isArchived"],
            "private": r["isPrivate"],
            "stars": r["stargazerCount"],
            "language": (r["primaryLanguage"] or {}).get("name"),
            "languageColor": (r["primaryLanguage"] or {}).get("color"),
            "lastCommit": commit.get("committedDate"),
            "lastCommitMessage": commit.get("messageHeadline"),
            "lastCommitUrl": commit.get("url"),
            "commits": (commit.get("history") or {}).get("totalCount"),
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
