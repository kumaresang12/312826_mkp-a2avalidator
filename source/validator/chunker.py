# chunker.py
from pathlib import Path
from typing import List, Dict
import re
from pathlib import Path

# Stable A2A SDK language extensions + config/docs
ALLOWED_EXT = {
    # Docs / schemas
    ".md", ".json", ".yaml", ".yml",

    # Python (stable)
    ".py",

    # Go (stable)
    ".go",

    # Java (stable)
    ".java",

    # JavaScript (stable)
    ".js",

    # C# / .NET (stable)
    ".cs",

    # Build / config
    ".toml", ".ini", ".cfg"
}

# Filenames without extensions but important for A2A servers
ALLOWED_FILENAMES = {
    "Dockerfile",
    "dockerfile",
    "requirements.txt",
    "pyproject.toml",
    "package.json",
    "pom.xml",
    "build.gradle",
    "go.mod",
    ".csproj",
}

def collect_files(repo_path: Path):
    """
    Collect all relevant source, config, and documentation files
    needed for language-agnostic A2A validation.
    """
    files = []
    for p in repo_path.rglob("*"):
        if not p.is_file():
            continue

        if p.suffix.lower() in ALLOWED_EXT:
            files.append(p)
        elif p.name in ALLOWED_FILENAMES:
            files.append(p)

    return files

def chunk_text(text: str, filename: str, max_chars: int = 8000) -> List[Dict[str, str]]:
    """
    Chunk text into LLM-friendly pieces, preserving source filename.
    """
    return [
        {
            "filename": filename,
            "content": text[i:i + max_chars],
        }
        for i in range(0, len(text), max_chars)
    ]

HASHED_DIR_PATTERN = re.compile(r"[^\\/]+-[a-f0-9]{40}[\\/](.*)", re.IGNORECASE)

def clean_filename(path: Path) -> str:
    """
    Remove repo root folder ending with a commit hash.
    """
    path_str = str(path)

    match = HASHED_DIR_PATTERN.search(path_str)
    if match:
        return match.group(1).replace("\\", "/")

    # fallback: just filename
    return path.name
