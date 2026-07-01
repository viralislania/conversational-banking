"""A2A server for the banking voice agent.

Exposes the LangGraph graph as an A2A-protocol endpoint that the Flutter
genui_a2a client can connect to via SSE.

Run:
    python -m src.server
    # or
    uvicorn src.server:app --host 0.0.0.0 --port 10002

Environment (via src/config.py / .env):
    AGENT_HOST, AGENT_PORT — bind address
    LLM_PROVIDER, GEMINI_API_KEY, etc.

The agent is stateless between connections; session continuity is maintained by
the client re-sending accumulated slots in each request body via task context.
"""
from __future__ import annotations

import json
import logging
import time
from typing import Any, AsyncIterable

import uvicorn
from a2a.server.agent_execution import AgentExecutor, RequestContext
from starlette.middleware.cors import CORSMiddleware
from a2a.server.apps import A2AStarletteApplication
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.tasks import TaskUpdater
from a2a.server.tasks.inmemory_task_store import InMemoryTaskStore
from a2a.types import (
    AgentCard,
    AgentCapabilities,
    AgentSkill,
    DataPart,
    Message,
    MessageSendParams,
    Part,
    Role,
    Task,
    TaskState,
    TextPart,
)
from a2ui.a2a.extension import get_a2ui_agent_extension
from a2ui.schema.constants import VERSION_0_9
from fastapi.middleware.cors import CORSMiddleware

from src.a2ui import to_parts
from src.config import settings
from src.graph import build_graph, initial_state

logger = logging.getLogger(__name__)

_graph = build_graph()

AGENT_CARD = AgentCard(
    name="BankingVoiceAgent",
    description="Indian-context banking assistant (EN/HI/Hinglish). Handles balance, statements, deposits, transfers, complaints and policy FAQs.",
    url=f"http://{settings.agent_host}:{settings.agent_port}/",
    version="0.1.0",
    default_input_modes=["text/plain", "application/json"],
    default_output_modes=["text/plain", "application/json", "application/json+a2ui"],
    capabilities=AgentCapabilities(
        streaming=True,
        extensions=[get_a2ui_agent_extension(version=VERSION_0_9)],
    ),
    skills=[
        AgentSkill(id="balance_inquiry",    name="Balance Inquiry",       description="Check account balances",                   tags=["balance", "account"]),
        AgentSkill(id="account_statement",  name="Account Statement",     description="View recent transactions",                 tags=["statement", "transactions"]),
        AgentSkill(id="open_fixed_deposit", name="Open Fixed Deposit",    description="Book FD/RD products",                     tags=["fd", "rd", "deposit"]),
        AgentSkill(id="fund_transfer",      name="Fund Transfer",         description="NEFT/IMPS payments with OTP",             tags=["transfer", "payment", "upi"]),
        AgentSkill(id="raise_complaint",    name="Raise Complaint",       description="Log a service complaint",                 tags=["complaint", "support"]),
        AgentSkill(id="pay_bill",           name="Pay Bills",             description="Pay credit card or electricity bills",    tags=["bills", "payment", "credit-card"]),
        AgentSkill(id="help_knowledge",     name="Help & Policy FAQ",     description="Answers from help docs",                  tags=["faq", "help", "policy"]),
    ],
)


def _extract_text(message: Message) -> str:
    parts = []
    for part in message.parts:
        p = part.root
        if isinstance(p, TextPart):
            parts.append(p.text)
    return " ".join(parts).strip()


def _data_parts(message: Message) -> list[dict[str, Any]]:
    """Return every DataPart's payload as a dict (decoding JSON strings)."""
    out: list[dict[str, Any]] = []
    for part in message.parts:
        p = part.root
        if isinstance(p, DataPart):
            data = p.data
            if isinstance(data, str):
                try:
                    data = json.loads(data)
                except Exception:
                    continue
            if isinstance(data, dict):
                out.append(data)
    return out


def _extract_action(message: Message) -> dict[str, Any] | None:
    """Return the A2UI action {name, context, surfaceId} for a surface
    interaction (button tap / picker submit), else None.

    The genui_a2a client forwards taps as a DataPart shaped
    ``{"version": "v0.9", "action": {...}}`` — see SurfaceController.handleUiEvent.
    """
    for data in _data_parts(message):
        action = data.get("action")
        if isinstance(action, dict) and action.get("name"):
            return action
    return None


# In-process session store keyed by the A2A context_id. The context_id is stable
# across a conversation (the genui_a2a connector captures it from the first
# response and re-sends it), so this is where multi-turn journey state lives —
# the client cannot round-trip the `_session` DataPart because the connector
# only forwards createSurface/updateComponents/updateDataModel/deleteSurface.
_SESSIONS: dict[str, dict[str, Any]] = {}

_SURFACE_KEYS = ("createSurface", "updateComponents", "updateDataModel", "deleteSurface")


def _uniquify_surfaces(msgs: list[dict], suffix: str) -> list[dict]:
    """Append a per-turn suffix to every surfaceId so each response renders as a
    new, independently-actionable tile in the chat (fixed IDs would otherwise
    update the previous turn's surface in place)."""
    for m in msgs:
        for key in _SURFACE_KEYS:
            block = m.get(key)
            if isinstance(block, dict) and "surfaceId" in block:
                block["surfaceId"] = f"{block['surfaceId']}-{suffix}"
    return msgs


def _to_number(v: Any) -> Any:
    try:
        return float(str(v).replace(",", "").replace("₹", "").strip())
    except (ValueError, TypeError):
        return v


# Maps a surface action event → the intent + slot updates that resume the
# matching journey node. Each entry keeps the prior journey's accumulated slots.
def _apply_action(action: dict[str, Any], prior: dict[str, Any]) -> dict[str, Any]:
    name  = action.get("name", "")
    actx  = action.get("context") or {}
    slots = dict(prior.get("slots", {}))
    intent: str | None = prior.get("intent")
    pending_action: str | None = None

    if name in ("show_statement", "show_txn_detail", "show_transactions"):
        intent, pending_action = "account_statement", "show_txn_detail"
    elif name == "show_txn":
        # Render the tapped row's actual transaction (fields travel in context).
        intent, pending_action = "account_statement", "show_txn_one"
        for k in ("txn_id", "counterparty", "amount", "status", "rail", "date", "reference"):
            if actx.get(k) is not None:
                slots[f"txn_{k}"] = actx[k]
    elif name == "select_product":
        intent = "open_fixed_deposit"
        slots["product_id"] = actx.get("product_id")
    elif name == "submit_amount":
        intent = "open_fixed_deposit"
        slots["amount"] = _to_number(actx.get("amount"))
    elif name == "select_payee":
        intent = "fund_transfer"
        slots["payee_id"] = actx.get("payee_id")
    elif name == "submit_rail":
        intent = "fund_transfer"
        rail = actx.get("rail")
        slots["rail"] = rail[0] if isinstance(rail, list) else rail
    elif name == "submit_otp":
        intent, pending_action = "fund_transfer", "await_otp"
        if actx.get("consent_id"):
            slots["consent_id"] = actx["consent_id"]
        slots["otp"] = str(actx.get("otp", "") or "")
    elif name == "confirm_deposit":
        intent, pending_action = "open_fixed_deposit", "confirm_deposit"
        if actx.get("booking_id"):
            slots["booking_id"] = actx["booking_id"]
        if actx.get("product_id"):
            slots["product_id"] = actx["product_id"]
        if actx.get("amount") is not None:
            slots["amount"] = _to_number(actx["amount"])
    elif name == "raise_complaint":
        intent = "raise_complaint"
        if actx.get("txn_id"):
            slots["txn_id"] = actx["txn_id"]
    elif name == "select_bill":
        intent = "pay_bill"
        slots["bill_id"] = actx.get("bill_id")
    elif name == "confirm_bill_pay":
        intent, pending_action = "pay_bill", "confirm_bill_pay"
        if actx.get("bill_id"):
            slots["bill_id"] = actx["bill_id"]

    return {"intent": intent, "slots": slots, "pending_action": pending_action}


def _coerce_slot(slot: str, text: str) -> Any:
    """Coerce a typed reply into the value type the awaited slot expects."""
    import re
    t = text.strip()
    if slot == "amount":
        m = re.search(r"[\d,]+(?:\.\d+)?", t)
        return _to_number(m.group()) if m else t
    if slot == "tenure_months":
        m = re.search(r"\d+", t)
        return int(m.group()) if m else t
    if slot == "otp":
        digits = re.sub(r"\D", "", t)
        return digits or t
    return t


_QUESTION_RE = __import__("re").compile(
    r"\?|\b(how|what|why|when|which|kaise|kya|kaun|kitne\s+din|documents?|"
    r"chahiye|process|matlab|difference|explain|batao?|bata\s+do)\b",
    __import__("re").IGNORECASE)


def _looks_like_slot_value(slot: str, text: str) -> bool:
    """Heuristic: is this typed reply the awaited slot value, or a barge-in
    question that should be re-classified (e.g. a KYC query mid-deposit)?"""
    import re
    t = text.strip()
    if slot in ("amount", "tenure_months", "otp"):
        # Numeric slots: a value-like reply has a number and little prose.
        return bool(re.search(r"\d", t)) and len(t.split()) <= 5 and not t.endswith("?")
    if slot == "description":
        # A complaint description is free text — but an obvious question that
        # isn't a complaint should still barge-in.
        return not _QUESTION_RE.search(t) or len(t.split()) > 6
    # payee_id / product_id etc. arrive as actions, not text; short replies only.
    return len(t.split()) <= 4 and not _QUESTION_RE.search(t)


class BankingAgentExecutor(AgentExecutor):
    """Runs the LangGraph graph and streams TextPart + DataPart A2UI messages."""

    async def execute(
        self,
        context: RequestContext,
        event_queue: EventQueue,
    ) -> None:
        updater = TaskUpdater(event_queue, context.task_id, context.context_id)

        t0 = time.perf_counter()
        try:
            await updater.submit()
            await updater.start_work()

            ctx_id      = context.context_id or context.task_id
            user_text   = _extract_text(context.message)
            action      = _extract_action(context.message)
            prior       = _SESSIONS.get(ctx_id, {})
            customer_id = prior.get("customer_id", "CUST001")

            # Guard: A2UI validation errors arrive as DataParts with
            # {"version":"v0.9","error":{...}}. Routing them through the graph
            # causes an infinite loop (empty user_msg + pending_action → same
            # journey re-executes → same broken surface → new validation error).
            # Silently ack them without touching session state.
            for dp in _data_parts(context.message):
                if dp.get("version") == "v0.9" and isinstance(dp.get("error"), dict):
                    logger.warning(
                        "A2UI validation error (ignored): %s",
                        dp["error"].get("message", "")[:120],
                    )
                    await updater.complete(message=updater.new_agent_message(parts=[]))
                    return

            # Resolve this turn into (intent, slots, pending_action, from_action).
            # Three cases: a surface action, a typed reply to an awaited slot, or
            # a fresh free-text message that needs classification.
            if action and action.get("name") == "ask_related":
                # A related-question chip is always derived from the RAG help
                # docs (see a2ui._RELATED_MAP), so it is a knowledge query by
                # construction. Force the help_knowledge intent + from_action so
                # classify() skips the LLM — re-classifying these short policy
                # questions is unreliable (e.g. "Daily UPI limit?" mis-classifies
                # as balance_inquiry/account_statement).
                user_msg       = str((action.get("context") or {}).get("question", ""))
                slots, pending_action, from_action = {}, None, True
                intent         = "help_knowledge"
                turn_kind      = "action:ask_related"
            elif action:
                applied        = _apply_action(action, prior)
                intent         = applied["intent"]
                slots          = applied["slots"]
                pending_action = applied["pending_action"]
                from_action    = True
                user_msg       = ""
                turn_kind      = f"action:{action.get('name')}"
            elif (prior.get("pending_slot") and user_text
                  and _looks_like_slot_value(prior["pending_slot"], user_text)):
                slot           = prior["pending_slot"]
                slots          = {**prior.get("slots", {}),
                                  slot: _coerce_slot(slot, user_text)}
                intent         = prior.get("intent")
                pending_action = prior.get("pending_action")
                from_action    = True
                user_msg       = user_text
                turn_kind      = f"slot:{slot}"
            else:
                user_msg       = user_text
                # Carry slots forward only while a journey is mid-flight.
                slots          = dict(prior.get("slots", {})) if prior.get("pending_action") else {}
                pending_action = prior.get("pending_action")
                intent         = None
                from_action    = False
                turn_kind      = "text"

            logger.info(
                "→ task=%s ctx=%s kind=%s intent=%s pending=%s msg=%r",
                context.task_id[:8], ctx_id[:8], turn_kind, intent,
                pending_action, user_msg[:120],
            )

            state  = initial_state(customer_id, user_msg, slots=slots,
                                   pending_action=pending_action,
                                   intent=intent, from_action=from_action)
            result = _graph.invoke(state)

            intent        = result.get("intent")
            response_text = result.get("response_text") or ""
            a2ui_msgs     = result.get("a2ui") or []

            logger.info(
                "← task=%s intent=%s a2ui_msgs=%d done=%s (%.0fms)",
                context.task_id[:8], intent, len(a2ui_msgs),
                result.get("done"), (time.perf_counter() - t0) * 1000,
            )

            out_parts: list[Part] = []

            # Text response
            if response_text:
                out_parts.append(Part(root=TextPart(type="text", text=response_text)))

            # A2UI payload — each dict becomes a DataPart tagged with
            # application/json+a2ui so genui_a2a routes it to the surface controller.
            otp_err_surface: str | None = None
            if a2ui_msgs:
                a2ui_msgs = _uniquify_surfaces(a2ui_msgs, context.task_id[:8])

                # Detect a new otp_error surface. If a previous one exists in
                # this session, prepend deleteSurface so only one error card
                # is visible at a time (avoids accumulating retry tiles).
                for m in a2ui_msgs:
                    sid = (m.get("createSurface") or {}).get("surfaceId", "")
                    if sid.startswith("otp_error-"):
                        otp_err_surface = sid
                        break
                if otp_err_surface:
                    prev_err = prior.get("otp_error_surface")
                    if prev_err and prev_err != otp_err_surface:
                        a2ui_msgs = [{"version": "v0.9",
                                      "deleteSurface": {"surfaceId": prev_err}}] + a2ui_msgs

                out_parts.extend(to_parts(a2ui_msgs))

            # Persist (or clear) the journey state for this context. A journey is
            # "live" while it waits on a pending action or slot; once it completes
            # we drop it so the next message starts clean.
            r_pending_action = result.get("pending_action")
            r_pending_slot   = result.get("pending_slot")
            if result.get("done", True) and not r_pending_action and not r_pending_slot:
                _SESSIONS.pop(ctx_id, None)
            else:
                _SESSIONS[ctx_id] = {
                    "customer_id":      customer_id,
                    "intent":           result.get("intent"),
                    "slots":            result.get("slots", {}),
                    "pending_action":   r_pending_action,
                    "pending_slot":     r_pending_slot,
                    "otp_error_surface": otp_err_surface or prior.get("otp_error_surface"),
                }

            # Session echo (informational; the connector drops this part, so the
            # authoritative state is the server-side _SESSIONS store above).
            out_parts.append(Part(root=DataPart(
                type="data",
                data={"_session": {
                    "pending_action": r_pending_action,
                    "pending_slot":   r_pending_slot,
                    "done":           result.get("done", True),
                }},
            )))

            # Send response via task-status-update(completed, message=...) rather
            # than artifact-update — the Flutter genui_a2a connector processes
            # TaskStatusUpdate.status.message parts but silently drops
            # artifact-update events due to a strict `as bool` cast on the
            # `append`/`lastChunk` fields in the pub.dev 0.9.0 generated code.
            agent_msg = updater.new_agent_message(parts=out_parts)
            await updater.complete(message=agent_msg)

        except Exception as exc:
            ms = (time.perf_counter() - t0) * 1000
            logger.exception("✗ task=%s ERROR (%.0fms): %s", context.task_id[:8], ms, exc)
            await updater.failed()

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        raise NotImplementedError("cancel not supported")


def create_app() -> A2AStarletteApplication:
    handler = DefaultRequestHandler(
        agent_executor=BankingAgentExecutor(),
        task_store=InMemoryTaskStore(),
    )
    return A2AStarletteApplication(
        agent_card=AGENT_CARD,
        http_handler=handler,
    )


app = create_app().build()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    uvicorn.run(
        "src.server:app",
        host=settings.agent_host,
        port=settings.agent_port,
        reload=False,
    )
