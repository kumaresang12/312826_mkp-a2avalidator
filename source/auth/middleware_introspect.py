# auth/middleware.py
from fastapi import Request
from fastapi.responses import JSONResponse
import requests
import jwt
import os
from dotenv import load_dotenv
if(os.path.exists(".env")):
    load_dotenv()

INTROSPECT_PATH = (
    "/realms/{realm}/protocol/openid-connect/token/introspect"
)

KEYCLOAK_BASE_URL = os.getenv("KEYCLOAK_BASE_URL")
REALM = os.getenv("KEYCLOAK_REALM")
CLIENT_ID = os.getenv("KEYCLOAK_CLIENT_ID")
CLIENT_SECRET = os.getenv("KEYCLOAK_CLIENT_SECRET")

async def jwt_introspection_middleware(request: Request, call_next):
    # Allow agent discovery without auth
    if request.url.path == "/.well-known/agent.json":
        return await call_next(request)

    # Allow agent discovery (A2A default)
    if request.url.path == "/.well-known/agent-card.json":
        return await call_next(request)

    # Extract token
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.lower().startswith("bearer "):
        return JSONResponse(
            status_code=401,
            content={"detail": "Missing Authorization Bearer token"},
        )

    token = auth_header.split(" ", 1)[1]

    try:
        introspect_url = (
            f"{KEYCLOAK_BASE_URL}"
            + INTROSPECT_PATH.format(
                realm=REALM
            )
        )

        response = requests.post(
            introspect_url,
            data={
                "token": token,
                "client_id": CLIENT_ID,
                "client_secret": CLIENT_SECRET,
            },
            timeout=5,
        )

        if response.status_code != 200:
            return JSONResponse(
                status_code=401,
                content={"detail": "Token introspection failed"},
            )

        data = response.json()
        if not data.get("active"):
            return JSONResponse(
                status_code=401,
                content={"detail": "Token is inactive"},
            )

        # Decode WITHOUT verifying signature (introspection already did)
        decoded = jwt.decode(token, options={"verify_signature": False})

        request.state.identity = {
            "user_id": decoded.get("sub"),
            "username": decoded.get("preferred_username"),
            "scope": data.get("scope"),
            "raw": decoded,
        }

    except Exception as e:
        return JSONResponse(
            status_code=401,
            content={"detail": f"Auth error: {str(e)}"},
        )

    # Auth succeeded BEFORE A2A starts streaming
    return await call_next(request)
