from pathlib import Path
from a2a.server.agent_execution.agent_executor import AgentExecutor
from a2a.server.agent_execution.context import RequestContext
from a2a.server.events.event_queue import EventQueue
from a2a.server.tasks import TaskUpdater
from a2a.types import TaskState, Part, DataPart, TextPart
from a2a.utils import new_task
from a2a.utils.message import new_agent_parts_message

from .repo_loader import clone_repo
from .agent import run_validator
from .models import A2AComplianceResult

import os
from dotenv import load_dotenv
if os.path.exists(".env"):
    load_dotenv()

class ValidatorAgentExecutor(AgentExecutor):

    class InputRequiredError(Exception):
        pass

    def require_env(self, var_name: str):
        value = os.getenv(var_name)
        if not value:
            raise self.InputRequiredError(
                f"{var_name} environment variable not set"
            )
        return value

    def status_message(
        self,
        *,
        text: str | None = None,
        contribution_id: str | None = None,
        validation_id: str | None = None,
        extra: dict | None = None,
    ):
        parts = []

        if text:
            parts.append(Part(root=TextPart(text=text)))

        dict_data = {
            "metadata": {
                "contribution_id": contribution_id,
                "validation_id": validation_id,
            },
            **(extra or {}),
        }

        parts.append(Part(root=DataPart(data=dict_data)))
        return new_agent_parts_message(parts=parts)

    def extract_metadata(self, context: RequestContext) -> tuple[str | None, str | None]:
        message = getattr(context, "message", None)
        if not message or not getattr(message, "parts", None):
            return None, None

        for part in message.parts:
            root = getattr(part, "root", None)
            if not root or getattr(root, "kind", None) != "data":
                continue

            data = getattr(root, "data", None) or {}
            meta = data.get("metadata") or {}

            return meta.get("contribution_id"), meta.get("validation_id")

        return None, None

    def extract_user_parts(self, context: RequestContext) -> dict:
        parsed = {"text": [], "data": [], "file": []}
        message = getattr(context, "message", None)
        if not message or not getattr(message, "parts", None):
            return parsed

        for part in message.parts:
            root = getattr(part, "root", None)
            if not root:
                continue

            kind = getattr(root, "kind", None)
            if kind == "text":
                parsed["text"].append(getattr(root, "text", None))
            elif kind == "data":
                parsed["data"].append(getattr(root, "data", None))
            elif kind == "file":
                parsed["file"].append(getattr(root, "file", None))
        return parsed

    async def execute(self, context: RequestContext, event_queue: EventQueue):

        # ---- Task setup ----
        task = context.current_task or new_task(context.message)  # type: ignore
        if not context.current_task:
            await event_queue.enqueue_event(task)

        updater = TaskUpdater(event_queue, task.id, task.context_id)

        # ---- Default state ----
        task_state = TaskState.failed
        final_text = "Validation failed"
        stage = "initialization"

        result = A2AComplianceResult(
            name="A2A Compliance Validator",
            status="failed",
            summary="Execution failed",
            checks=[],
        )

        contribution_id = None
        validation_id = None

        try:
            # ---- Environment validation ----
            stage = "environment validation"

            SCM_MCP_URL = self.require_env("SCM_MCP_URL")
            AZURE_API_VERSION = self.require_env("AZURE_API_VERSION")
            LLM_CONFIG_API = self.require_env("LLM_CONFIG_API")

            # ---- Metadata extraction ----
            stage = "metadata extraction"
            contribution_id, validation_id = self.extract_metadata(context)

            await updater.update_status(
                TaskState.working,
                self.status_message(
                    text="Running A2A Compliance Validator",
                    contribution_id=contribution_id,
                    validation_id=validation_id,
                ),
            )

            # ---- Input extraction ----
            stage = "input extraction"
            parsed_parts = self.extract_user_parts(context)
            data_inputs = parsed_parts["data"]

            if not data_inputs:
                raise self.InputRequiredError("Input data missing")

            repo_info = data_inputs[0]

            repo_url = repo_info.get("repo_url")
            token = repo_info.get("token")
            agent_name = repo_info.get("contribution_agent")
            branch_name = repo_info.get("branch")
            scm_type = repo_info.get("scm_type")

            if not repo_url or not token or not agent_name:
                raise self.InputRequiredError(
                    "Missing repo_url, token, or contribution_agent"
                )

            # ---- Clone repository ----
            stage = "repository cloning"
            await updater.update_status(
                TaskState.working,
                self.status_message(
                    text="Cloning repository",
                    contribution_id=contribution_id,
                    validation_id=validation_id,
                ),
            )

            BASE_DIR = Path("/tmp/repos")
            MCP_SERVERS = {
                "MCP_STORE": {
                    "url": f"{SCM_MCP_URL}",
                    "transport": "streamable_http",
                }
            }

            repo_path = await clone_repo(
                repo_url=repo_url,
                token=token,
                agent_name=agent_name,
                base_dir=BASE_DIR,
                contribution_id=f"contribute_{contribution_id}",
                branch=branch_name,
                mcp_servers=MCP_SERVERS,
                scm_type=scm_type,
            )

            await updater.update_status(
                TaskState.working,
                self.status_message(
                    text="Repository cloned",
                    contribution_id=contribution_id,
                    validation_id=validation_id,
                ),
            )

            # ---- Run validator ----
            stage = "validation execution"
            await updater.update_status(
                TaskState.working,
                self.status_message(
                    text="Starting validation checks",
                    contribution_id=contribution_id,
                    validation_id=validation_id,
                ),
            )

            validator_result = await run_validator(
                repo_path=repo_path,
                agent_name=agent_name,
                contribution_id=contribution_id            )

            if validator_result:
                result = validator_result.model_dump()

                if "status" in result and result["status"] == "completed":
                    task_state = TaskState.completed
                    final_text = "Validation completed successfully"
                else:
                    task_state = TaskState.failed
                    final_text = "Validation failed"
            
            else:
                raise Exception(
                    f"Validator agent failed to generate report"
                )

        except self.InputRequiredError as e:
            task_state = TaskState.input_required
            final_text = str(e)
            result.status = "failed"
            result.summary = f"Input required: {str(e)}"

        except Exception as e:
            task_state = TaskState.failed
            final_text = f"{stage} failed"
            result.status = "failed"
            result.summary = f"{stage} failed: {str(e)}"


        finally:
            # ---- EXACTLY ONE artifact ----
            await updater.add_artifact(
                [
                    Part(
                        root=DataPart(
                            data={
                                "metadata": {
                                    "contribution_id": contribution_id,
                                    "validation_id": validation_id,
                                },
                                "result": result,
                            }
                        )
                    )
                ],
                name="validation_result",
            )

            is_final = task_state in {
                TaskState.completed,
                TaskState.failed,
                TaskState.input_required,
            }

            await updater.update_status(
                task_state,
                self.status_message(
                    text=final_text,
                    contribution_id=contribution_id,
                    validation_id=validation_id,
                ),
                final=is_final,
            )
            # await updater.complete()

    async def cancel(self, context: RequestContext, event_queue: EventQueue):
        raise NotImplementedError("Cancel not supported for ValidatorAgentExecutor")
