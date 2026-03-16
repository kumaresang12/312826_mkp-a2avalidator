# agent.py
from pathlib import Path
from .chunker import collect_files, chunk_text, clean_filename
from .llm_validator import validate_repo_chunks

async def run_validator(repo_path: Path, agent_name: str, contribution_id: str):
    files = collect_files(repo_path)

    chunks = []
    for f in files:
        try:
            text = f.read_text(errors="ignore")
            filename = clean_filename(f)
            chunks.extend(chunk_text(text, filename=filename))
        except Exception:
            continue

    return await validate_repo_chunks(chunks, contribution_id)

