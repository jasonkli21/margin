import hashlib
import logging
import os
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID, uuid4

import firebase_admin
from fastapi import APIRouter, Depends, FastAPI, Form, Header, Query, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ValidationError
from sqlalchemy import create_engine, text
from starlette.exceptions import HTTPException
from starlette.formparsers import MultiPartParser
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from margin.adapters.auth import firebase, verify
from margin.adapters.config import database_url
from margin.adapters.csv_import import MAX_BYTES, parse
from margin.adapters.intake import Extraction, extract
from margin.adapters.store import Store
from margin.application.contracts import (
    Business,
    Create,
    Created,
    Draft,
    Overview,
    Period,
    Publish,
    Published,
    Report,
    Rules,
    Settings,
    Setup,
)
from margin.application.decisions import (
    Listing,
    Preview,
    SavePlan,
    Source,
    Version,
)
from margin.application.errors import Problem
from margin.application.exports import Reports
from margin.application.outcomes import (
    Aligned,
    Answer,
    ComparisonSelection,
    Confirmation,
    Entry,
    Receipt,
    ReviewPage,
)
from margin.application.workspace import (
    ConfirmWork,
    Findings,
    Library,
    Work,
    WorkPreview,
    Workspace,
)
from margin.domain.menu import MenuView
from margin.domain.planning import Scenario
from margin.domain.statements import Basis, Convention, Inputs, Month


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.config = firebase()
    engine = create_engine(
        database_url(),
        pool_size=4,
        max_overflow=0,
        pool_timeout=4,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={"prepare_threshold": None},
    )
    try:
        with engine.connect() as conn:
            if not conn.scalar(
                text("""SELECT current_user='margin_runtime' AND NOT rolsuper AND NOT rolbypassrls
                AND NOT pg_has_role(current_user,'margin_migrate','MEMBER')
                AND NOT has_schema_privilege(current_user,'public','CREATE')
                AND NOT has_column_privilege('public.workspace_versions','ordinal','INSERT')
                AND NOT has_column_privilege('public.workspace_versions','created_at','INSERT')
                AND (SELECT count(*)=4 FROM pg_class WHERE oid IN
                  ('public.workspace_versions'::regclass,'public.outcome_reviews'::regclass,'public.deletion_jobs'::regclass,'public.pilot_events'::regclass)
                  AND relforcerowsecurity AND row_security_active(oid)
                  AND NOT has_any_column_privilege(oid,'UPDATE')
                  AND NOT has_table_privilege(oid,'DELETE,TRUNCATE,TRIGGER'))
                AND NOT has_any_column_privilege('public.deletion_jobs','SELECT,INSERT')
                AND NOT has_column_privilege('public.outcome_reviews','reviewed_at','INSERT')
                AND NOT has_column_privilege('public.outcome_reviews','id','INSERT')
                AND NOT has_column_privilege('public.pilot_events','occurred_at','INSERT')
                AND NOT EXISTS (SELECT FROM pg_class WHERE oid IN
                    ('public.revisions'::regclass,'public.statement_lines'::regclass,'public.audit_events'::regclass)
                    AND (NOT relforcerowsecurity OR NOT row_security_active(oid)
                        OR has_any_column_privilege(oid,'UPDATE')
                        OR has_table_privilege(oid,'DELETE,TRUNCATE,TRIGGER')))
                AND NOT EXISTS (SELECT FROM pg_roles worker WHERE worker.rolname='margin_maintenance'
                    AND pg_has_role(current_user,worker.oid,'MEMBER'))
                AND NOT has_function_privilege('claim_deletion()','EXECUTE')
                AND NOT has_function_privilege('finish_deletion(uuid)','EXECUTE')
                AND NOT has_function_privilege('retention(boolean)','EXECUTE')
                AND NOT rolcreaterole AND NOT rolcreatedb
                AND row_security_active('public.businesses')
                AND row_security_active('public.plans') AND row_security_active('public.plan_versions')
                AND (SELECT count(*)=2 FROM pg_class WHERE oid IN
                    ('public.plans'::regclass,'public.plan_versions'::regclass) AND relforcerowsecurity)
                AND NOT has_any_column_privilege('public.plan_versions','UPDATE')
                AND NOT has_column_privilege('public.plan_versions','created_tx','INSERT')
                AND NOT has_column_privilege('public.plan_versions','created_at','INSERT')
                AND NOT has_column_privilege('public.plans','current_id','INSERT')
                AND NOT has_column_privilege('public.plans','version','INSERT')
                AND NOT has_column_privilege('public.plans','business_id','UPDATE')
                AND NOT has_column_privilege('public.plans','id','UPDATE')
                AND NOT has_table_privilege('public.plans','DELETE,TRUNCATE,TRIGGER')
                AND NOT has_table_privilege('public.plan_versions','DELETE,TRUNCATE,TRIGGER') FROM pg_roles WHERE rolname=current_user""")
            ):
                raise RuntimeError("Restricted runtime role required")
        app.state.engine = engine
        yield
    finally:
        engine.dispose()
        firebase_admin.delete_app(firebase_admin.get_app())


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
logging.getLogger("python_multipart").disabled = True
logging.getLogger("python_multipart.multipart").disabled = True
MultiPartParser.spool_max_size = 3 * 1024 * 1024


def error(
    request: Request, status: int, message: str, details: list[str] | None = None
) -> JSONResponse:
    return JSONResponse(
        {
            "code": status,
            "request_id": str(request.state.rid),
            "message": message,
            "details": details or [],
        },
        status_code=status,
    )


class Boundary:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        req = Request(scope, receive)
        req.state.rid = uuid4()
        path = scope["path"]
        private = path.startswith("/api")
        started = False

        async def headers(event: Message) -> None:
            nonlocal started
            if event["type"] == "http.response.start":
                started = True
                cache = (
                    "no-store"
                    if private
                    else "public, max-age=31536000, immutable"
                    if path.startswith("/assets/") and event["status"] == 200
                    else "no-cache"
                )
                csp = "default-src 'self'; base-uri 'none'; object-src 'none'; frame-ancestors 'none'; style-src 'self' 'unsafe-inline'; script-src 'self' https://apis.google.com; connect-src 'self' https://*.googleapis.com http://127.0.0.1:9099; frame-src https://*.firebaseapp.com https://accounts.google.com; img-src 'self' data:"
                if not req.app.state.config["emulator"]:
                    csp = csp.replace(" http://127.0.0.1:9099", "")
                event["headers"].extend(
                    [
                        (b"cache-control", cache.encode()),
                        (b"x-content-type-options", b"nosniff"),
                        (b"referrer-policy", b"no-referrer"),
                        (b"content-security-policy", csp.encode()),
                        (b"x-request-id", str(req.state.rid).encode()),
                    ]
                )
            await send(event)

        if private and req.method in ("POST", "PATCH", "PUT", "DELETE"):
            multipart = req.headers.get("content-type", "").startswith("multipart/form-data")
            body = bytearray()
            async for chunk in req.stream():
                if len(body) + len(chunk) > (MAX_BYTES + 16384 if multipart else 5 * 1024 * 1024):
                    await error(req, 413, "Request too large.")(scope, receive, headers)
                    return
                body.extend(chunk)
            if multipart and path.endswith("/drafts"):
                scope["path"] = path + "/import"

            async def buffered() -> Message:
                nonlocal body
                data = bytes(body)
                body.clear()
                return {"type": "http.request", "body": data, "more_body": False}

            receive = buffered
        try:
            await self.app(scope, receive, headers)
        except Exception as exc:
            if started:
                raise
            logging.getLogger(__name__).error(
                "request=%s failure=%s", req.state.rid, type(exc).__name__
            )
            await error(req, 500, "Unable to complete request. Retry with the same input.")(
                scope, receive, headers
            )


app.add_middleware(Boundary)


@app.exception_handler(Problem)
async def problem(req: Request, exc: Problem) -> Response:
    return error(req, exc.status, exc.message, exc.details)


@app.exception_handler(HTTPException)
async def http_error(req: Request, exc: HTTPException) -> Response:
    return error(
        req,
        exc.status_code,
        "Resource unavailable." if exc.status_code == 404 else "Invalid request.",
    )


@app.exception_handler(RequestValidationError)
@app.exception_handler(ValidationError)
async def invalid(req: Request, exc: RequestValidationError | ValidationError) -> Response:
    return error(
        req,
        422,
        "Check the highlighted fields.",
        [
            (
                "Unknown field"
                if e["type"] == "extra_forbidden"
                or any(k in e["loc"] for k in ("coverage", "fixed", "ratios"))
                else ".".join(map(str, e["loc"]))[:100]
            )
            + " · "
            + e["type"]
            for e in exc.errors()[:20]
        ],
    )


bearer = HTTPBearer(auto_error=False)


async def one_file(request: Request) -> None:
    form = await request.form()
    if (
        len(form) != len(form.multi_items())
        or sum(not isinstance(v, str) for v in form.values()) != 1
    ):
        raise Problem(422, "Upload one file and one value per field.")


def session(
    request: Request, token: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
) -> Iterator[Reports]:
    endpoint = request.scope["endpoint"]
    closing = endpoint is close_account
    exporting = endpoint is download
    uid = verify(
        "Bearer " + token.credentials if token else "",
        closing or (exporting and request.query_params.get("scope") == "account"),
    )
    with request.app.state.engine.begin() as conn:
        read = (request.method == "GET" and not exporting) or request.url.path.endswith(
            ("/previews", "/comparisons", "/extract")
        )
        if read:
            conn.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"))
        db = Store(conn, uid, request.state.rid)
        if not closing and db.one("SELECT closed_owner() closed")["closed"]:
            raise Problem(401, "Account closed.")
        if not closing and (business := request.path_params.get("business_id")):
            try:
                bid = UUID(str(business))
            except ValueError as exc:
                raise Problem(404, "Resource unavailable.") from exc
            db.authorize(bid, not read)
        yield Reports(db)


Use = Annotated[Reports, Depends(session, scope="function")]
Key = Annotated[UUID, Header(alias="Idempotency-Key")]
Tag = Annotated[str | None, Header(alias="If-Match")]


class ErrorResponse(BaseModel):
    code: int
    message: str
    request_id: UUID
    details: list[str]


api = APIRouter(
    prefix="/api/v1",
    responses={
        code: {"model": ErrorResponse} for code in [401, 403, 404, 409, 412, 413, 422, 429, 500]
    },
)


# Explicit router parameter keeps the tenant in generated OpenAPI paths.
def tenant(business_id: UUID) -> UUID:
    return business_id


b = APIRouter(prefix="/businesses/{business_id}", dependencies=[Depends(tenant)])


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@api.get("/config")
def config(request: Request) -> dict[str, str]:
    return dict(request.app.state.config)


@api.get("/me")
def me(service: Use) -> Business | None:
    return service.me()


@api.post("/businesses")
def create_business(data: Setup, key: Key, service: Use) -> Business:
    return service.setup(data, key)


@b.get("/settings")
def settings(service: Use, response: Response) -> Settings:
    result = service.settings()
    response.headers["ETag"] = f'"{result.business.version}"'
    return result


@b.patch("/settings")
def change(data: Setup, service: Use, response: Response, tag: Tag = None) -> Settings:
    result = service.change(data, tag)
    response.headers["ETag"] = f'"{result.business.version}"'
    return result


@b.get("/recurring-rules")
def rules(service: Use, response: Response) -> Rules:
    result = service.rules()
    response.headers["ETag"] = f'"{result.version}"'
    return result


@b.put("/recurring-rules")
def set_rules(data: Rules, service: Use, response: Response, tag: Tag = None) -> Rules:
    result = service.set_rules(data, tag)
    response.headers["ETag"] = f'"{result.version}"'
    return result


@b.post("/drafts")
def create(data: Create, key: Key, service: Use, response: Response) -> Created:
    result = service.create(data, key)
    if result.draft:
        response.headers["ETag"] = f'"{result.draft.version}"'
    return result


@b.post("/drafts/import", dependencies=[Depends(one_file)])
def upload(
    service: Use,
    key: Key,
    response: Response,
    file: UploadFile,
    month: Annotated[str, Form()],
    basis: Annotated[Basis, Form()],
    convention: Annotated[Convention, Form()],
    base: Annotated[UUID | None, Form()] = None,
    replace: Annotated[UUID | None, Form()] = None,
    label: Annotated[str, Form()] = "label",
    amount: Annotated[str, Form()] = "amount",
    account_key: Annotated[str, Form()] = "account_key",
    category: Annotated[str, Form()] = "category",
    tag: Tag = None,
) -> Created:
    columns = {"label": label, "amount": amount, "account_key": account_key, "category": category}
    raw = file.file.read(MAX_BYTES + 1)
    data = Create(
        month=month,
        base=base,
        inputs=Inputs(basis=basis, convention=convention, lines=parse(raw, columns)),
    )
    result = service.create(data, key, hashlib.sha256(raw).hexdigest(), replace, tag, columns)
    if result.draft:
        response.headers["ETag"] = f'"{result.draft.version}"'
    return result


@b.get("/drafts/{id}")
def draft(id: UUID, service: Use, response: Response) -> Draft:
    result = service.draft(id)
    response.headers["ETag"] = f'"{result.version}"'
    return result


@b.patch("/drafts/{id}")
def edit(
    id: UUID, data: Inputs, service: Use, response: Response, tag: Tag = None, preview: bool = False
) -> Draft:
    result = service.edit(id, data, tag, preview)
    response.headers["ETag"] = f'"{result.version}"'
    return result


@b.delete("/drafts/{id}", status_code=204)
def discard(id: UUID, service: Use, tag: Tag = None) -> None:
    service.discard(id, tag)


@b.post("/drafts/{id}/publish")
def publish(id: UUID, body: Publish, key: Key, service: Use, tag: Tag = None) -> Published:
    return service.publish(id, body, key, tag)


@b.get("/periods")
def periods(
    service: Use,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=120)] = 60,
) -> list[Period]:
    return service.periods(offset, limit)


@b.get("/revisions/{id}")
def report(id: UUID, service: Use) -> Report:
    return service.report(id)


@b.get("/overview")
def overview(service: Use, revision: UUID | None = None, compare: UUID | None = None) -> Overview:
    return service.overview(revision, compare)


@b.get("/baselines/{id}")
def planning_source(id: UUID, service: Use) -> Source:
    return service.source(id)


@b.post("/previews")
def preview(data: Scenario, service: Use) -> Preview:
    return service.preview(data)


@b.get("/plans")
def plans(
    service: Use, target: Month | None = None, offset: Annotated[int, Query(ge=0, le=1000000)] = 0
) -> list[Listing]:
    return service.summaries(None, offset, target)


@b.get("/plans/{id}/versions")
def history(
    id: UUID, service: Use, offset: Annotated[int, Query(ge=0, le=1000000)] = 0
) -> list[Listing]:
    return service.summaries(id, offset)


def tagged(response: Response, value: Version) -> Version:
    response.headers["ETag"] = f'"{value.sequence}"'
    return value


@b.get("/plans/{id}")
def decision(id: UUID, service: Use, response: Response, version: UUID | None = None) -> Version:
    return tagged(response, service.version(id, version))


@b.post("/plans")
def new_plan(data: SavePlan, key: Key, service: Use, response: Response) -> Version:
    return tagged(response, service.save(data, key))


@b.post("/plans/{id}/versions")
def revise_plan(
    id: UUID, data: SavePlan, key: Key, service: Use, response: Response, tag: Tag = None
) -> Version:
    return tagged(response, service.save(data, key, id, tag))


@b.post("/comparisons")
def comparison(data: ComparisonSelection, service: Use) -> list[Aligned]:
    return service.aligned(data)


@b.get("/outcomes/{version}")
def outcome(
    version: UUID, service: Use, revision: UUID | None = None, review: UUID | None = None
) -> ReviewPage:
    return service.outcome(service.version(None, version), revision, review)


@b.post("/reviews")
def record_review(data: Answer, key: Key, service: Use) -> Entry:
    return service.review(data, key)


@b.get(
    "/export",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/csv": {}, "application/zip": {}}}},
)
def download(
    scope: Literal["statement", "comparison", "account", "workspace"],
    service: Use,
    versions: Annotated[list[UUID] | None, Query(max_length=3)] = None,
    revision: UUID | None = None,
    review: UUID | None = None,
    waiting: bool = False,
) -> Response:
    raw, ref = service.export(scope, revision, versions, review, waiting)
    archive = scope == "account"
    filename = "margin-" + scope + (".zip" if archive else ".csv")
    return StreamingResponse(
        (raw[i : i + 65536] for i in range(0, len(raw), 65536)),
        media_type="application/zip" if archive else "text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(len(raw)),
            "X-Export-ID": str(ref),
        },
    )


@b.post("/exports/{ref}/completed", status_code=204)
def completion(ref: UUID, service: Use) -> None:
    service.completed(ref)


@b.delete("", status_code=202)
def close_account(business_id: UUID, data: Confirmation, key: Key, service: Use) -> Receipt:
    return service.close(business_id, data, key)


@b.get("/workspace")
def library(service: Use) -> Library:
    return Workspace(service.db).library()


@b.get("/menu")
def current_menu(service: Use, as_of: date | None = None) -> MenuView:
    return Workspace(service.db).menu(as_of)


@b.get("/insights")
def findings(service: Use) -> Findings:
    return Workspace(service.db).findings()


@b.get("/workspace/{ref}")
def saved_work(ref: UUID, service: Use) -> WorkPreview:
    return Workspace(service.db).get_work(ref)


@b.post("/workspace/previews")
def preview_work(data: Work, service: Use) -> WorkPreview:
    return Workspace(service.db).work_preview(data)


@b.post("/workspace")
def confirm_work(data: ConfirmWork, key: Key, service: Use, tag: Tag = None) -> WorkPreview:
    return Workspace(service.db).confirm(data, key, tag)


@b.post("/intake/extract", dependencies=[Depends(one_file)])
def intake(
    file: UploadFile, kind: Annotated[Literal["invoice", "mix"], Form()], service: Use
) -> Extraction:
    return extract(file.file.read(MAX_BYTES + 1), kind, file.filename or "")


api.include_router(b)
app.include_router(api)
dist = Path(os.getenv("WEB_DIST", "apps/web/dist"))
if (dist / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=dist / "assets"))


@app.api_route(
    "/api/{path:path}",
    methods=["POST", "PATCH", "PUT", "DELETE", "OPTIONS", "HEAD"],
    include_in_schema=False,
)
def missing_api(path: str) -> None:
    raise Problem(404, "Resource unavailable.")


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str) -> Response:
    if path.split("/")[0] in ("api", "health") or not (dist / "index.html").exists():
        raise Problem(404, "Resource unavailable.")
    return FileResponse(
        dist
        / (
            path
            if path in {"sample.json", "template.csv", "invoice.csv", "mix.csv"}
            else "index.html"
        )
    )
