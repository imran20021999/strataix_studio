"""Executing a queued run under a lease.

A run's checkpoints live under `thread_id = run_id`, so a run whose worker died continues from
the last finished step. The lease makes sure only one worker advances it at a time.
"""

import logging
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from uuid import UUID

from langchain_core.runnables import RunnableConfig
from sqlalchemy.orm import Session

from ..engine.compiler import compile_flow
from ..engine.errors import FlowStepError, NeedsReview, RunInterrupted
from ..engine.spec import FlowVersionSpec
from ..errors import ApiError
from ..llm import model_error_for
from ..models import Run
from ..repositories import checkpoints, run_leases
from ..repositories import flows as flows_repo
from ..repositories import users as users_repo
from ..tenancy import tenant_sessions
from .common import transaction
from .flow_steps import FlowDeps, StepBuilder
from .run_control import LeasedRunControl, RunLimits
from .run_events import Notify, clip, record

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
LEASE_SECONDS = 30.0
# Graph steps, not model calls: several per flow node, plus each agent step's tool rounds.
RECURSION_LIMIT = 500
STALE_BATCH = 100


@dataclass(frozen=True)
class Worker:
    """Who is executing runs, and with what."""

    session_factory: Callable[[], Session]
    deps: FlowDeps
    database_url: str
    owner: str
    limits: RunLimits = RunLimits()
    lease_seconds: float = LEASE_SECONDS
    # Set on shutdown: the run is handed back at its next step.
    stop: threading.Event = field(default_factory=threading.Event)
    # Tells watching streams that a run has new events.
    notify: Notify = lambda run_id: None


@dataclass(frozen=True)
class Outcome:
    status: str
    # A queued run of the same workspace that may now start.
    next_run_id: UUID | None = None


def execute_run(worker: Worker, tenant_id: UUID, run_id: UUID) -> Outcome:
    """Claim and run or resume one run. A run that cannot be claimed is left alone."""
    sessions = tenant_sessions(worker.session_factory, tenant_id)
    with sessions() as db:
        run = flows_repo.get_run(db, run_id)
        if run is None:
            return Outcome("missing")
        if not _claim(db, run, worker, tenant_id):
            db.refresh(run)
            return Outcome(run.status)
        status = _run_claimed(db, run, worker, sessions, tenant_id)
        next_run_id = None if status in ("queued", "running") else run_leases.next_waiting(db)
    return Outcome(status, next_run_id)


def _claim(db: Session, run: Run, worker: Worker, tenant_id: UUID) -> bool:
    if run.status not in ("queued", "running"):
        return False
    with transaction(db):
        limit = run_leases.lock_tenant(db, tenant_id)
        if run_leases.running_elsewhere(db, run.id) >= limit:
            run_leases.touch(db, run.id)
            claimed = False
        else:
            claimed = run_leases.claim(db, run.id, worker.owner, worker.lease_seconds)
            if claimed:
                db.refresh(run)
                record(db, run.id, worker.owner, "start", {"attempt": run.attempts})
    if claimed:
        worker.notify(run.id)
    db.refresh(run)
    return claimed


def _run_claimed(
    db: Session,
    run: Run,
    worker: Worker,
    sessions: Callable[[], Session],
    tenant_id: UUID,
) -> str:
    if run.cancel_requested:
        return _finish(db, run.id, worker, "cancelled")
    if run.attempts > MAX_ATTEMPTS:
        error = f"The run was interrupted {MAX_ATTEMPTS} times."
        return _finish(db, run.id, worker, "failed", error=error)
    control = LeasedRunControl(
        sessions,
        run.id,
        worker.owner,
        worker.limits,
        worker.stop,
        run.active_seconds,
        worker.notify,
    )
    with (
        _heartbeat(worker, sessions, run.id, control),
        checkpoints.open_checkpointer(worker.database_url, tenant_id) as saver,
    ):
        try:
            output = _invoke(db, run, worker.deps, sessions, saver, control)
        except RunInterrupted as exc:
            return _interrupted(db, run.id, worker, control, exc.reason)
        except NeedsReview as exc:
            return _finish(db, run.id, worker, "needs_review", control, error=exc.message)
        except Exception as exc:
            return _finish(db, run.id, worker, "failed", control, error=_describe(exc))
        return _finish(db, run.id, worker, "succeeded", control, output=output)


def _invoke(
    db: Session,
    run: Run,
    deps: FlowDeps,
    sessions: Callable[[], Session],
    saver: checkpoints.PostgresSaver,
    control: LeasedRunControl,
) -> str:
    version = flows_repo.get_version(db, run.flow_version_id)
    user = users_repo.get_by_id(db, run.user_id)
    assert version is not None and user is not None  # both cascade-delete the run
    spec = FlowVersionSpec.model_validate(version.spec_json)
    builder = StepBuilder(db, user, deps, sessions)
    graph = compile_flow(spec.flow, builder.agents(spec), builder.mcp_steps(spec), saver, control)
    config: RunnableConfig = {
        "configurable": {"thread_id": str(run.id)},
        "recursion_limit": RECURSION_LIMIT,
    }
    resuming = saver.get_tuple(config) is not None
    run_input = run.input
    # No database transaction is held while models and tools work.
    db.commit()
    # "sync" saves each step before the next begins, so a killed worker loses only that step.
    state = graph.invoke(None if resuming else {"input": run_input}, config, durability="sync")
    return str(state["output"])


@contextmanager
def _heartbeat(
    worker: Worker, sessions: Callable[[], Session], run_id: UUID, control: LeasedRunControl
) -> Iterator[None]:
    """Renew the lease and record running time while the run is being worked on."""
    done = threading.Event()

    def beat() -> None:
        while not done.wait(worker.lease_seconds / 3):
            try:
                with sessions() as db, transaction(db):
                    run_leases.renew(
                        db, run_id, worker.owner, worker.lease_seconds, control.elapsed()
                    )
            except Exception:
                logger.warning("Could not renew the lease of run %s", run_id, exc_info=True)

    thread = threading.Thread(target=beat, daemon=True)
    thread.start()
    try:
        yield
    finally:
        done.set()
        thread.join()


def _interrupted(
    db: Session, run_id: UUID, worker: Worker, control: LeasedRunControl, reason: str
) -> str:
    if reason == "cancelled":
        return _finish(db, run_id, worker, "cancelled", control)
    if reason == "shutdown":
        with transaction(db):
            record(db, run_id, worker.owner, "status", {"status": "queued"})
            run_leases.update_owned(
                db,
                run_id,
                worker.owner,
                status="queued",
                lease_owner=None,
                lease_expires_at=None,
                # A deploy is not a failed attempt.
                attempts=Run.attempts - 1,
                active_seconds=control.elapsed(),
            )
        worker.notify(run_id)
        return "queued"
    logger.warning("Lost the lease of run %s; leaving it to its new owner", run_id)
    return "running"


def _finish(
    db: Session,
    run_id: UUID,
    worker: Worker,
    status: str,
    control: LeasedRunControl | None = None,
    *,
    output: str | None = None,
    error: str | None = None,
) -> str:
    values: dict[str, object] = {
        "status": status,
        "output": output,
        "error": error,
        "lease_owner": None,
        "lease_expires_at": None,
    }
    if control is not None:
        values["active_seconds"] = control.elapsed()
    done = {"status": status, "output": output and clip(output), "error": error}
    try:
        with transaction(db):
            record(db, run_id, worker.owner, "done", done)
            run_leases.update_owned(db, run_id, worker.owner, **values)
    except RunInterrupted:
        return "running"  # another worker holds the run now
    worker.notify(run_id)
    return status


def _describe(exc: Exception) -> str:
    """A message safe to store and show; anything unexpected is only logged by type."""
    if isinstance(exc, FlowStepError | ApiError):
        return exc.message
    model_error = model_error_for(exc)
    if model_error is not None:
        return model_error.message
    logger.error("Flow run crashed: %s", type(exc).__name__, exc_info=True)
    return "The run failed unexpectedly."


def stale_runs(
    session_factory: Callable[[], Session], queued_seconds: int
) -> list[tuple[UUID, UUID]]:
    """Unfinished runs nobody holds, marked so the next pass leaves them for a while."""
    with session_factory() as db:
        found = run_leases.stale_runs(db, queued_seconds, STALE_BATCH)
    for tenant_id, run_id in found:
        with tenant_sessions(session_factory, tenant_id)() as db, transaction(db):
            run_leases.touch(db, run_id)
    return found
