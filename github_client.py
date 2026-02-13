"""GitHub client for fetching PR diffs from public repos."""

import re
import requests
from models import PRInfo


def parse_pr_url(url: str) -> tuple[str, str, int]:
    """Extract owner, repo, and PR number from a GitHub PR URL."""
    pattern = r"github\.com/([^/]+)/([^/]+)/pull/(\d+)"
    match = re.search(pattern, url)
    if not match:
        raise ValueError(f"Invalid GitHub PR URL: {url}")
    return match.group(1), match.group(2), int(match.group(3))


def fetch_pr_info(url: str) -> PRInfo:
    """Fetch PR metadata and diff from a public GitHub repo."""
    owner, repo, pr_number = parse_pr_url(url)

    # Fetch PR metadata
    api_url = f"https://api.github.com/repos/{owner}/{repo}/pulls/{pr_number}"
    resp = requests.get(api_url, headers={"Accept": "application/vnd.github.v3+json"})
    resp.raise_for_status()
    pr_data = resp.json()

    # Fetch the diff
    diff_resp = requests.get(api_url, headers={"Accept": "application/vnd.github.v3.diff"})
    diff_resp.raise_for_status()
    diff = diff_resp.text

    # Fetch files changed
    files_resp = requests.get(f"{api_url}/files", headers={"Accept": "application/vnd.github.v3+json"})
    files_resp.raise_for_status()
    files_changed = [f["filename"] for f in files_resp.json()]

    return PRInfo(
        url=url,
        owner=owner,
        repo=repo,
        pr_number=pr_number,
        title=pr_data.get("title", ""),
        description=pr_data.get("body", "") or "",
        diff=diff,
        files_changed=files_changed,
        base_branch=pr_data.get("base", {}).get("ref", "main"),
        head_branch=pr_data.get("head", {}).get("ref", ""),
    )
