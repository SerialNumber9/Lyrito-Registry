"""Stable public evidence URL. No dependency on mutable names or catalog order."""
from hashlib import sha256
import re

BASE = "https://serialnumber9.github.io/Lyrito-Registry/reports/"


def report_url(repo_url, digest):
    if (".." in repo_url or not re.fullmatch(
            r"https://github\.com/[\w.-]+/[\w.-]+/tree/[a-f0-9]{40}/[\w./-]+", repo_url)
            or not re.fullmatch("[0-9a-f]{64}", digest)):
        raise ValueError("Expected an exact signed source and SHA-256")
    return BASE + sha256(f"{repo_url}\n{digest}".encode()).hexdigest() + "/"
