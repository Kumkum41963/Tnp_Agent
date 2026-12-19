from typing import Any, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from backend.integrations.gemini import extract_requirements_from_chunks
from backend.schemas.extraction import ExtractedRequirements


class IntakeState(TypedDict, total=False):
    company_hint: str | None
    chunks: list[dict[str, Any]]
    skip_extract: bool
    extracted: dict[str, Any]
    has_conflicts: bool
    conflict_resolution: dict[str, Any] | None
    form_approved: bool
    status: str


# def extract_node(state: IntakeState) -> IntakeState:
#     extracted: ExtractedRequirements = extract_requirements_from_chunks(
#         state.get("chunks", []),
#         company_hint=state.get("company_hint"),
#     )
#     has_conflicts = len(extracted.conflicts) > 0
#     return {
#         "extracted": extracted.model_dump(),
#         "has_conflicts": has_conflicts,
#         "status": "needs_conflict_review" if has_conflicts else "pending_form_approval",
#     }

def extract_node(state: IntakeState) -> IntakeState:
    if state.get("skip_extract"):
        extracted_dict = state.get("extracted") or {}
        conflicts = extracted_dict.get("conflicts") or []
        has_conflicts = bool(state.get("has_conflicts")) or len(conflicts) > 0
        return {
            "extracted": extracted_dict,
            "has_conflicts": has_conflicts,
            "status": "needs_conflict_review" if has_conflicts else "pending_form_approval",
        }

    extracted: ExtractedRequirements = extract_requirements_from_chunks(
        state.get("chunks", []),
        company_hint=state.get("company_hint"),
    )
    has_conflicts = len(extracted.conflicts) > 0
    return {
        "extracted": extracted.model_dump(),
        "has_conflicts": has_conflicts,
        "status": "needs_conflict_review" if has_conflicts else "pending_form_approval",
    }


def route_after_extract(state: IntakeState) -> str:
    return "conflict_gate" if state.get("has_conflicts") else "approval_gate"


def conflict_gate_node(state: IntakeState) -> IntakeState:
    decision = interrupt(
        {
            "gate": "conflict_review",
            "conflicts": state.get("extracted", {}).get("conflicts", []),
        }
    )
    return {
        "conflict_resolution": decision,
        "status": "pending_form_approval",
    }


def approval_gate_node(state: IntakeState) -> IntakeState:
    decision = interrupt(
        {
            "gate": "form_approval",
            "form_fields": state.get("extracted", {}).get("form_fields", []),
        }
    )
    approved = bool(decision.get("approved")) if isinstance(decision, dict) else bool(decision)
    return {
        "form_approved": approved,
        "status": "form_approved" if approved else "rejected",
    }


def build_intake_graph(checkpointer: Any | None = None):
    builder = StateGraph(IntakeState)
    builder.add_node("extract", extract_node)
    builder.add_node("conflict_gate", conflict_gate_node)
    builder.add_node("approval_gate", approval_gate_node)

    builder.add_edge(START, "extract")
    builder.add_conditional_edges(
        "extract",
        route_after_extract,
        {
            "conflict_gate": "conflict_gate",
            "approval_gate": "approval_gate",
        },
    )
    builder.add_edge("conflict_gate", "approval_gate")
    builder.add_edge("approval_gate", END)

    return builder.compile(checkpointer=checkpointer or MemorySaver())


intake_graph = build_intake_graph()


