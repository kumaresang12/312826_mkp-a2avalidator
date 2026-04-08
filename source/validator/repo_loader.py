# repo_loader.py

import base64
import io
import json
import zipfile
from pathlib import Path
from typing import Dict, Optional, Any
from urllib.parse import urlparse

from langchain_mcp_adapters.client import MultiServerMCPClient

def _parse_github_repo_url(repo_url: str) -> tuple[str, str]:
    """
    Example:
    https://github.com/org_name/repo_name
    https://github.company.com/org_name/repo_name

    Returns:
    base_url -> https://github.com
    repo     -> org_name/repo_name
    """
    parsed = urlparse(repo_url)

    if not parsed.scheme or not parsed.netloc:
        raise ValueError("Invalid GitHub repo URL")

    path = parsed.path.strip("/")

    # Expect owner/repo
    if path.count("/") != 1:
        raise ValueError("Invalid GitHub repo URL format (expected owner/repo)")

    base_url = f"{parsed.scheme}://{parsed.netloc}"
    repo = path

    return base_url, repo

def _parse_gitlab_repo_url(repo_url: str) -> tuple[str, str]:
    """
    Examples:
    https://gitlab.com/group/repo
    https://gitlab.com/group/subgroup/repo
    https://DNS/gitlab/group/repo

    Returns:
    base_url -> https://gitlab.com OR https://DNS/gitlab
    repo     -> group[/subgroup]/repo
    """
    parsed = urlparse(repo_url)

    if not parsed.scheme or not parsed.netloc:
        raise ValueError("Invalid GitLab repo URL")

    path_parts = [p for p in parsed.path.split("/") if p]

    if len(path_parts) < 2:
        raise ValueError("Invalid GitLab repo URL format")

    # Case: GitLab is hosted behind a proxy under `/gitlab`
    if path_parts[0].lower() == "gitlab":
        base_url = f"{parsed.scheme}://{parsed.netloc}/gitlab"
        repo = "/".join(path_parts[1:])
    else:
        base_url = f"{parsed.scheme}://{parsed.netloc}"
        repo = "/".join(path_parts)

    return base_url, repo

def extract_zip_base64(response: Any) -> str:
    """
    Extract zip_base64 from MCP tool response.
    Supports:
    - JSON string
    - dict
    - list
    - MCP text wrappers: {"type": "text", "text": "..."}
    """

    def _walk(obj: Any) -> str | None:
        """Recursively walk response tree to find zip_base64"""
        # JSON string → parse
        if isinstance(obj, str):
            try:
                obj = json.loads(obj)
            except json.JSONDecodeError:
                return None

        # List → walk each item
        if isinstance(obj, list):
            for item in obj:
                result = _walk(item)
                if result:
                    return result
            return None

        # MCP text wrapper
        if isinstance(obj, dict) and obj.get("type") == "text" and "text" in obj:
            return _walk(obj["text"])

        # Normal MCP payload
        if isinstance(obj, dict):
            zip_section = obj.get("zip_base64")
            if isinstance(zip_section, dict):
                data = zip_section.get("data")
                if isinstance(data, dict):
                    zip_base64 = data.get("zip_base64")
                    if zip_base64:
                        return zip_base64

        return None

    zip_base64 = _walk(response)

    if not zip_base64:
        raise RuntimeError("ZIP base64 data not found in MCP response")

    return zip_base64

async def clone_repo(
    repo_url: str,
    token: str,
    agent_name: str,
    base_dir: Path,
    contribution_id: str,
    branch: str = "master",
    scm_type: str = "gitlab",
    mcp_servers: Optional[Dict] = None,
) -> Path:
    """
    Download and extract a repository ZIP using MCP tools directly:
        - download_repo_zip
    """

    # ---- Parse clone URL ----
    base_url, repo =  None, None
    if scm_type == 'ado':
        base_url, repo = "", ""
    elif scm_type =='gitlab':
        base_url, repo =  _parse_gitlab_repo_url(repo_url)
    elif scm_type == 'github':
        base_url, repo = _parse_github_repo_url(repo_url)

    # ---- Workspace ----
    safe_agent_name = agent_name.replace(" ", "")
    workspace = base_dir / f"{contribution_id}_{safe_agent_name}"
    workspace.mkdir(parents=True, exist_ok=True)

    # ---- MCP client & tools ----
    client = MultiServerMCPClient(mcp_servers or {})
    tools_list = await client.get_tools()
    tools = {tool.name: tool for tool in tools_list}

    if "download_repo_zip" not in tools:
        raise RuntimeError("download_repo_zip tool not found")

    download_zip_tool = tools["download_repo_zip"]
    # ---- Download ZIP ----
    response = await download_zip_tool.ainvoke(
        {
            "scm_type": scm_type,
            "base_url": base_url,
            "repo": repo,
            "branch": branch,
            "token": token,
        }
    )
    zip_base64: Optional[str] = None

    # ---- Extract ZIP ----
    zip_base64 = extract_zip_base64(response)

    if not zip_base64:
        raise RuntimeError("ZIP base64 data not returned by download_repo_zip")

    # ---- Decode & extract ----
    try:
        zip_bytes = base64.b64decode(zip_base64)
    except Exception as e:
        raise RuntimeError("Failed to decode base64 ZIP") from e

    try:
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
            z.extractall(workspace)
    except zipfile.BadZipFile:
        raise RuntimeError("Decoded content is not a valid ZIP archive")

    return workspace

# Create repository using mcp server
async def create_repo(
    base_url: str,
    org_name: str,
    repo_name: str,
    admin_token: str,
    collaborator_username: str,
    description: str,
    visibility: str = "private",
    branch: str = "main",
    scm_type: str = "gitlab",
    mcp_servers: Optional[Dict] = None,
) -> str:

    try:
        safe_agent_name = repo_name.replace(" ", "")
        repo_name_to_create = f"{safe_agent_name}"

        # ---- MCP client & tools ----
        client = MultiServerMCPClient(mcp_servers or {})
        tools_list = await client.get_tools()
        tools = {tool.name: tool for tool in tools_list}

        if "provision_repo_with_collaborator" not in tools:
            raise RuntimeError("provision_repo_with_collaborator tool not found")

        create_repo_and_add_user_tool = tools["provision_repo_with_collaborator"]
        response = await create_repo_and_add_user_tool.ainvoke(
            {
                "scm_type": scm_type,
                "base_url": base_url,
                "org_name": org_name,
                "repo_name": repo_name_to_create,
                "admin_token": admin_token,
                "collaborator_username": collaborator_username,
                "visibility": visibility,
                "description": description
            }
        )

        def _walk(obj: Any) -> str | None:
            """Recursively walk response tree to find zip_base64"""
            # 1️⃣ JSON string → parse
            if isinstance(obj, str):
                try:
                    obj = json.loads(obj)
                except json.JSONDecodeError:
                    return None

            # 2️⃣ List → walk each item
            if isinstance(obj, list):
                for item in obj:
                    result = _walk(item)
                    if result:
                        return result
                return None

            # 3️⃣ MCP text wrapper
            if isinstance(obj, dict) and obj.get("type") == "text" and "text" in obj:
                return _walk(obj["text"])

            # 4️⃣ Normal MCP payload
            if isinstance(obj, dict):
                return obj

            return None

        resp_dict = _walk(response)

        print("Create repo response: ",resp_dict)
        return resp_dict
    
    except Exception as e:
        return str(e)

# Create repository using mcp server
async def delete_repo(
    base_url: str,
    org_name: str,
    repo_name: str,
    admin_token: str,
    collaborator_username: str,
    branch: str = "main",
    scm_type: str = "gitlab",
    mcp_servers: Optional[Dict] = None,
) -> str:

    try:
        safe_agent_name = repo_name.replace(" ", "")
        repo_name_to_create = f"{safe_agent_name}"

        # ---- MCP client & tools ----
        client = MultiServerMCPClient(mcp_servers or {})
        tools_list = await client.get_tools()
        tools = {tool.name: tool for tool in tools_list}

        if "deprovision_repo_and_revoke_access" not in tools:
            raise RuntimeError("deprovision_repo_and_revoke_access tool not found")

        revoke_and_delete_repo_tool = tools["deprovision_repo_and_revoke_access"]

        response = await revoke_and_delete_repo_tool.ainvoke(
            {
                "scm_type": scm_type,
                "base_url": base_url,
                "org_name": org_name,
                "repo_name": repo_name_to_create,
                "admin_token": admin_token,
                "collaborator_username": collaborator_username
            }
        )

        def _walk(obj: Any) -> str | None:
            """Recursively walk response tree to find zip_base64"""
            # 1️⃣ JSON string → parse
            if isinstance(obj, str):
                try:
                    obj = json.loads(obj)
                except json.JSONDecodeError:
                    return None

            # 2️⃣ List → walk each item
            if isinstance(obj, list):
                for item in obj:
                    result = _walk(item)
                    if result:
                        return result
                return None

            # 3️⃣ MCP text wrapper
            if isinstance(obj, dict) and obj.get("type") == "text" and "text" in obj:
                return _walk(obj["text"])

            # 4️⃣ Normal MCP payload
            if isinstance(obj, dict):
                return obj

            return None

        resp_dict = _walk(response)

        
        print("Delete repo response: ",resp_dict)
        return resp_dict
    
    except Exception as e:
        return str(e)