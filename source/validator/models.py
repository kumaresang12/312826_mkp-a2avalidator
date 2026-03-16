# models.py
from pydantic import BaseModel
from typing import List, Optional, Dict, Any, Literal

class A2AIssue(BaseModel):
    cause: str
    origin: str
    fix_recommendation: str

class A2ACheck(BaseModel):
    name: str
    status: Literal["PASS", "FAIL"]
    details: dict

class A2ALLMResult(BaseModel):
    summary: str
    checks: List[A2ACheck]


class A2AComplianceResult(BaseModel):
    name: str
    status: str
    summary: str
    checks: List[A2ACheck]


