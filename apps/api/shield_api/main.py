import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from shield_api import models  # noqa: F401
from shield_api.database import Base, engine
from shield_api.errors import ShieldAPIError, error_response, shield_error_handler
from shield_api.routes.catalogues import router as catalogues_router
from shield_api.routes.policies import router as policies_router
from shield_api.routes.releases import router as releases_router
from shield_api.signing import create_signing_service
from shield_api.storage import _default_store, configure_artifact_store


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Local demo only. Production deployments use reviewed SQL migrations.
    Base.metadata.create_all(engine)
    yield


app = FastAPI(
    title="Shield AI Services",
    version="0.1.0",
    description="Catalogue, filter-list, policy, release, and reporting services",
    lifespan=lifespan,
)
configure_artifact_store(app, _default_store)
app.state.signing_service = create_signing_service()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "If-None-Match",
        "X-Demo-Role",
        "X-Demo-Subject",
        "X-Demo-Tenant",
    ],
)


@app.middleware("http")
async def add_request_id(request: Request, call_next) -> JSONResponse:
    request.state.request_id = str(uuid.uuid4())
    response = await call_next(request)
    response.headers["X-Request-ID"] = request.state.request_id
    return response


app.add_exception_handler(ShieldAPIError, shield_error_handler)


@app.exception_handler(RequestValidationError)
async def request_validation_handler(
    request: Request, error: RequestValidationError
) -> JSONResponse:
    return error_response(
        request,
        422,
        "REQUEST_VALIDATION_FAILED",
        "Request validation failed",
        error.errors(),
    )


@app.get("/healthz", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok", "service": "shield-ai-services"}


app.include_router(catalogues_router)
app.include_router(policies_router)
app.include_router(releases_router)
