"""
bot.py
======
FastAPI application for the magicpin Vera Composer.
Exposes the 5 endpoints required by the judge harness.
"""

import asyncio
import time
import traceback
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from composer.contexts import ContextStore, ConversationStore
from composer.engine import Composer
from conversation.handler import respond

app = FastAPI()

from fastapi.exceptions import RequestValidationError

# ===================================================================
# Global exception handler — ensures no 500 / malformed JSON ever
# ===================================================================

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=400,
        content={
            "accepted": False,
            "reason": "malformed_request",
            "details": exc.errors()
        }
    )

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    print(f"Global exception on {request.url.path}: {exc}")
    traceback.print_exc()
    path = request.url.path
    if path == "/v1/tick":
        return JSONResponse(status_code=200, content={"actions": []})
    elif path == "/v1/reply":
        return JSONResponse(status_code=200, content={
            "action": "send",
            "body": "I'm having trouble processing that right now. Let's catch up later.",
            "cta": "open_ended",
            "rationale": f"Fallback due to exception: {exc}"
        })
    elif path == "/v1/context":
        return JSONResponse(status_code=400, content={
            "accepted": False,
            "reason": "internal_error",
            "details": str(exc)
        })
    else:
        return JSONResponse(status_code=500, content={"error": "Internal server error"})


# ===================================================================
# Global state (in-memory, persists across calls within same process)
# ===================================================================

START_TIME = time.time()
SUBMITTED_AT = datetime.now(timezone.utc).isoformat() + "Z"   # fixed at startup

store = ContextStore()
conv_store = ConversationStore()
composer = Composer()

# suppression_key -> expires_at ISO string
suppressions: dict[str, str] = {}


# ===================================================================
# Endpoints
# ===================================================================

@app.get("/v1/healthz")
async def healthz():
    return {
        "status": "ok",
        "uptime_seconds": int(time.time() - START_TIME),
        "contexts_loaded": store.counts()
    }


@app.get("/v1/metadata")
async def metadata():
    return {
        "team_name": "Antigravity Agents",
        "team_members": ["Varun Kumar"],
        "model": "gemini-3.5-flash",
        "approach": "Single-prompt composer with per-trigger-kind framing + hard constraint validation (no URLs, no taboos, temperature=0)",
        "contact_email": "varun@example.com",
        "version": "1.0.0",
        "submitted_at": SUBMITTED_AT,
    }


# ===================================================================
# POST /v1/context
# ===================================================================

class CtxBody(BaseModel):
    scope: str
    context_id: str
    version: int
    payload: dict[str, Any]
    delivered_at: Optional[str] = None   # optional — not required by spec


@app.post("/v1/context")
async def push_context(body: CtxBody):
    result = store.store(body.scope, body.context_id, body.version, body.payload)
    if not result.accepted:
        if result.reason == "stale_version":
            return JSONResponse(status_code=409, content={
                "accepted": False,
                "reason": "stale_version",
                "current_version": result.current_version
            })
        else:
            return JSONResponse(status_code=400, content={
                "accepted": False,
                "reason": result.reason,
                "details": result.details
            })

    return {
        "accepted": True,
        "ack_id": result.ack_id,
        "stored_at": result.stored_at
    }

@app.get("/v1/debug")
async def debug_store():
    # Dump the store to see exactly what parsed as None
    dump = {}
    for k, v in store._store.items():
        scope, cid = k
        dump[f"{scope}_{cid}"] = {
            "version": v["version"],
            "payload": v["payload"],
            "parsed": v["parsed"] is not None
        }
    return dump


# ===================================================================
# POST /v1/tick
# ===================================================================

class TickBody(BaseModel):
    now: str
    available_triggers: list[str] = Field(default_factory=list)


@app.post("/v1/tick")
async def tick(body: TickBody):
    tick_start = time.time()
    candidates = []
    seen_suppression_keys: set[str] = set()

    for trg_id in body.available_triggers:
        if len(candidates) >= 20:
            break

        resolved = store.resolve(trg_id)
        if not resolved:
            print(f"WARNING: Trigger '{trg_id}' could not be resolved! Check that Category, Merchant, Customer (if any), and Trigger were all pushed correctly and had no typos.")
            continue

        trigger = resolved["trigger"]
        supp_key = trigger.suppression_key

        # Skip if already suppressed or duplicated within this tick
        if supp_key in seen_suppression_keys or (supp_key in suppressions and body.now < suppressions[supp_key]):
            print(f"WARNING: Trigger '{trg_id}' is suppressed until {suppressions.get(supp_key, 'this tick')}.")
            continue

        seen_suppression_keys.add(supp_key)
        candidates.append((trg_id, resolved, trigger))

    if not candidates:
        return {"actions": []}

    sem = asyncio.Semaphore(10)

    async def _compose_one(trg_id: str, resolved: dict[str, Any], trigger: Any):
        async with sem:
            try:
                msg = await asyncio.to_thread(
                    composer.compose,
                    category=resolved["category"],
                    merchant=resolved["merchant"],
                    trigger=trigger,
                    customer=resolved["customer"],
                )
                return trg_id, trigger, msg, None
            except Exception as e:
                return trg_id, trigger, None, e

    tasks = [asyncio.create_task(_compose_one(tid, res, trg)) for tid, res, trg in candidates]
    remaining_budget = max(1.0, 25.0 - (time.time() - tick_start))
    done, pending = await asyncio.wait(tasks, timeout=remaining_budget)

    for task in pending:
        task.cancel()

    actions = []
    for task in tasks:
        if task not in done or task.cancelled():
            continue
        trg_id, trigger, msg, err = task.result()
        if err is not None:
            print(f"Error composing for {trg_id}: {err}")
            actions.append({
                "conversation_id": "error",
                "merchant_id": "error",
                "customer_id": "error",
                "send_as": "vera",
                "trigger_id": trg_id,
                "template_name": None,
                "template_params": [],
                "body": f"Error composing: {err}",
                "cta": "none",
                "suppression_key": "error",
                "rationale": "ERROR"
            })
            continue

        conv_id = f"conv_{trigger.merchant_id}_{trigger.kind}_{uuid.uuid4().hex[:4]}"
        conv_store.record_vera_send(
            conversation_id=conv_id,
            merchant_id=trigger.merchant_id,
            customer_id=trigger.customer_id,
            body=msg.body
        )
        actions.append({
            "conversation_id": conv_id,
            "merchant_id": trigger.merchant_id,
            "customer_id": trigger.customer_id,
            "send_as": msg.send_as,
            "trigger_id": trg_id,
            "template_name": msg.template_name,
            "template_params": msg.template_params,
            "body": msg.body,
            "cta": msg.cta,
            "suppression_key": msg.suppression_key,
            "rationale": msg.rationale,
        })
        suppressions[msg.suppression_key] = trigger.expires_at

    return {"actions": actions}


# ===================================================================
# POST /v1/reply
# ===================================================================

class ReplyBody(BaseModel):
    conversation_id: str
    merchant_id: Optional[str] = None
    customer_id: Optional[str] = None
    from_role: str
    message: str
    received_at: Optional[str] = None   # optional — will default to now in handler
    turn_number: Optional[int] = None   # optional — not used for state logic


@app.post("/v1/reply")
async def reply(body: ReplyBody):
    # Persist the incoming message first
    conv_store.record_incoming(
        conversation_id=body.conversation_id,
        from_role=body.from_role,
        body=body.message,
        received_at=body.received_at,
        merchant_id=body.merchant_id,
        customer_id=body.customer_id
    )

    return await asyncio.to_thread(
        respond,
        conversation_id=body.conversation_id,
        merchant_id=body.merchant_id,
        customer_id=body.customer_id,
        from_role=body.from_role,
        message=body.message,
        turn_number=body.turn_number or 1,
        store=store,
        conv_store=conv_store,
        composer=composer
    )


# ===================================================================
# POST /v1/teardown  (optional — per testing-brief §11)
# ===================================================================

@app.post("/v1/teardown")
async def teardown():
    store._store.clear()
    conv_store._convs.clear()
    suppressions.clear()
    return {"status": "wiped"}
