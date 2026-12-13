"""Git operations (requirement M1): clone, pull, list branches, safe errors."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import List

GITHUB_URL = re.compile(
    r"^(https://github\.com/|git@github\.com:)"
    r"(?P<owner>[\w.-]+)/(?P<repo>[\w.-]+?)(\.git)?/?$"
)


class RepoError(Exception):
    """Base class for all repository errors."""


class InvalidURLError(RepoError):
    """The URL is not a GitHub repository URL."""


class RepoNotFoundError(RepoError):
    """The repository does not exist or is private."""


class NetworkError(RepoError):
    """Git could not reach the server."""


class RepoManager:
    """Thin wrapper around the ``git`` command line."""

    def __init__(self, allow_local: bool = False, timeout: int = 300) -> None:
        self.allow_local = allow_local  # allows local paths (used by the tests)
        self.timeout = timeout

    @staticmethod
    def repo_name(url: str) -> str:
        """Return the repository name from a URL or path."""
        match = GITHUB_URL.match(url.strip())
        if match:
            return match.group("repo")
        return Path(url.rstrip("/")).stem

    def validate_url(self, url: str) -> str:
        """Return the cleaned URL or raise InvalidURLError."""
        url = url.strip()
        if GITHUB_URL.match(url):
            return url
        if self.allow_local and Path(url).exists():
            return url
        raise InvalidURLError(
            f"'{url}' is not a valid GitHub URL "
            "(expected https://github.com/<owner>/<repo>)"
        )

    def _git(self, args: List[str], cwd: Path = None) -> str:
        if shutil.which("git") is None:
            raise RepoError("git is not installed or not on PATH")
        env = dict(os.environ, GIT_TERMINAL_PROMPT="0")  # never ask for a password
        try:
            result = subprocess.run(
                ["git"] + args,
                cwd=cwd,
                capture_output=True,
                text=True,
                check=False,
                env=env,
                timeout=self.timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise NetworkError("git timed out; check your connection") from exc
        if result.returncode != 0:
            self._raise_for(result.stderr.strip())
        return result.stdout

    @staticmethod
    def _raise_for(stderr: str) -> None:
        low = stderr.lower()
        if any(s in low for s in ("could not resolve host", "unable to access")):
            raise NetworkError(f"Network error: {stderr}")
        if any(
            s in low
            for s in (
                "not found",
                "authentication failed",
                "could not read username",
                "terminal prompts disabled",
                "does not exist",
            )
        ):
            raise RepoNotFoundError(
                "Repository not found or private (private repositories are "
                f"not supported): {stderr}"
            )
        raise RepoError(f"git failed: {stderr}")

    def clone(self, url: str, dest: Path) -> Path:
        """Clone ``url`` into ``dest`` (shallow history is not used)."""
        url = self.validate_url(url)
        dest = Path(dest)
        if dest.exists() and any(dest.iterdir()):
            raise RepoError(f"Destination {dest} already exists and is not empty")
        dest.parent.mkdir(parents=True, exist_ok=True)
        self._git(["clone", url, str(dest)])
        return dest

    def pull(self, path: Path) -> str:
        """Fetch and merge the latest changes; returns git's message."""
        return self._git(["pull", "--ff-only"], cwd=Path(path)).strip()

    def branches(self, path: Path) -> List[str]:
        """List local and remote branch names (the symbolic HEAD is left out)."""
        output = self._git(["branch", "-a", "--format=%(refname)"], Path(path))
        names = []
        for line in output.splitlines():
            name = line.strip()
            for prefix in ("refs/heads/", "refs/remotes/"):
                if name.startswith(prefix):
                    name = name[len(prefix) :]
            if name and not name.endswith("/HEAD"):
                names.append(name)
        return names

    def clone_or_pull(self, url: str, dest: Path) -> Path:
        """Clone if ``dest`` is missing, otherwise pull the latest changes."""
        dest = Path(dest)
        if (dest / ".git").is_dir():
            self.pull(dest)
            return dest
        return self.clone(url, dest)
