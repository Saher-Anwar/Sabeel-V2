"""``GET /v1/health`` (02 §3.1): public; the target of the synthetic check (04 O-6)."""

from typing import Literal

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.api.deps import ServicesDep
from app.api.errors import problem
from app.api.router import public

router = APIRouter()


class HealthChecks(BaseModel):
    db: Literal["ok", "fail"]


class Health(BaseModel):
    status: Literal["ok"]
    checks: HealthChecks


@router.get("/v1/health", operation_id="getHealth", response_model=Health, **public())
def get_health(services: ServicesDep) -> Health | JSONResponse:
    """200 when the database answers ``SELECT 1`` within 500 ms, else 503 with the failing check."""
    if services.health.database_ok():
        return Health(status="ok", checks=HealthChecks(db="ok"))
    return problem(
        "service_unavailable", headers={"Retry-After": "5"}, extra={"checks": {"db": "fail"}}
    )
