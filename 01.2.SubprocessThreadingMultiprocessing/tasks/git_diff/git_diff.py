import subprocess
from pathlib import Path


def get_changed_dirs(git_path: Path, from_commit_hash: str, to_commit_hash: str) -> set[Path]:
    """
    Get directories whose content was changed between two specified commits.

    :param git_path: path to git repo directory
    :param from_commit_hash: hash of commit to diff from
    :param to_commit_hash: hash of commit to diff to
    :return: set of changed directories between specified commits
    """

    result = subprocess.run(
        ["git", "diff", "--name-only", from_commit_hash, to_commit_hash],
        cwd=git_path,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=True,
    )

    changed_dirs: set[Path] = set()

    for line in result.stdout.splitlines():
        line = line.strip()
        if line:
            top_level_dir = Path(line).parts[0]
            changed_dirs.add((git_path / top_level_dir).resolve())

    return changed_dirs
