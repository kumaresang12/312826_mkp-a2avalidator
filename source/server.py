# server.py
import uvicorn
from fastapi import FastAPI

from a2a.types import AgentCard, AgentSkill, AgentCapabilities, SecurityScheme, HTTPAuthSecurityScheme
from a2a.server.request_handlers.default_request_handler import DefaultRequestHandler
from a2a.server.tasks import InMemoryTaskStore
from a2a.server.events import InMemoryQueueManager
from a2a.server.apps.jsonrpc.fastapi_app import A2AFastAPIApplication

from validator.stream_executer_new import ValidatorAgentExecutor
from auth.middleware_introspect import jwt_introspection_middleware

import os
from dotenv import load_dotenv
if(os.path.exists(".env")):
    load_dotenv()

HOST = "0.0.0.0"
PORT = int(os.getenv("PORT", "10000"))
IS_PROD = os.getenv("SERVER_MODE", "development") == "production"

PROXY_PATH = "/a2avalidator"
AGENT_BASE_PATH = "/"

if IS_PROD:
    AGENT_PUBLIC_URL = f"{os.getenv("APP_URL")}{PROXY_PATH}"
else:
    AGENT_PUBLIC_URL = f"http://localhost:{PORT}"

def get_agent_card(host: str, port: int) -> AgentCard:
    capabilities = AgentCapabilities(streaming=True, pushNotifications=False)

    skill = AgentSkill(
        id="a2a_compliance_validation_tool",
        name="A2A Compliance Validation Tool",
        description="Validates A2A compliance using static source code",
        input_modes=["application/json"],
        output_modes=["application/json"],
        examples=[
            "Validate a repo for A2A compliance using provided clone URL and token"
        ],
        tags=["compliance", "a2a"],
    )
    full_url = f"{AGENT_PUBLIC_URL}{AGENT_BASE_PATH}"

    return AgentCard(
        name="A2A Compliance Validator",
        description="A2A compliance validator",
        url=full_url,
        version="1.0.0",
        defaultInputModes=["application/json"],
        defaultOutputModes=["application/json"],
        capabilities=capabilities,
        skills=[skill],
        preferred_transport="JSONRPC",
        securitySchemes={
            "BearerAuth": SecurityScheme(
                root=HTTPAuthSecurityScheme(
                    type="http",
                    scheme="bearer",
                    bearerFormat="JWT",
                )
            )
        },
        security=[{"BearerAuth": []}],
    )

def build_server() -> FastAPI:
    agent_card = get_agent_card(HOST, PORT)

    executor = ValidatorAgentExecutor()
    handler = DefaultRequestHandler(
        agent_executor=executor,
        task_store=InMemoryTaskStore(),
        queue_manager=InMemoryQueueManager(),
    )

    a2a_app = A2AFastAPIApplication(
        agent_card=agent_card,
        http_handler=handler,
    ).build()
    
    # Mount under base path
    if AGENT_BASE_PATH and AGENT_BASE_PATH != "":
        root = FastAPI()
        # AUTH MIDDLEWARE HERE
        root.middleware("http")(jwt_introspection_middleware)
        root.mount(AGENT_BASE_PATH, a2a_app)
        return root

app = build_server()

if __name__ == "__main__":
    uvicorn.run("server:app", host=HOST, port=PORT, reload=True)
