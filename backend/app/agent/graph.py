"""LangGraph workflow for Genie.

    START -> parse -> resolve -> route -> {order | search | recommend | menu | edit... | confirm | reject |
                                           track | cancel | reorder | clarify | general} -> END

The graph is compiled once; per-turn dependencies (MCP client, emitter, profile) are passed through
``config["configurable"]["genie"]``.
"""
from __future__ import annotations

from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph

from app.agent.nodes import Genie
from app.agent.state import GenieState

ROUTES = {
    "ORDER_FOOD": "order", "SEARCH_FOOD": "search", "RECOMMEND_FOOD": "recommend", "BROWSE_MENU": "menu",
    "ADD_ITEM": "add_item", "UPDATE_QUANTITY": "update_quantity", "REMOVE_ITEM": "remove_item",
    "SWAP_ITEM": "swap_item", "VIEW_CART": "view_cart", "PREVIEW_ORDER": "preview", "CONFIRM_ORDER": "confirm",
    "REJECT_ORDER": "reject", "TRACK_ORDER": "track", "CANCEL_ORDER": "cancel", "REORDER": "reorder",
    "CLARIFY": "clarify", "GENERAL_QUESTION": "general", "SET_CONSTRAINTS": "set_constraints",
}
HANDLERS = {
    "order": "order_food", "search": "search_food", "recommend": "recommend", "menu": "browse_menu",
    "add_item": "add_item", "update_quantity": "update_quantity", "remove_item": "remove_item",
    "swap_item": "swap_item", "view_cart": "view_cart", "preview": "preview", "confirm": "confirm",
    "reject": "reject", "track": "track", "cancel": "cancel", "reorder": "reorder", "clarify": "clarify",
    "general": "general", "set_constraints": "set_constraints",
}


def _g(config: RunnableConfig) -> Genie:
    return config["configurable"]["genie"]


def _node(method: str):
    async def run(state: GenieState, config: RunnableConfig) -> dict[str, Any]:
        return dict(await getattr(_g(config), method)(state))
    run.__name__ = method
    return run


def route(state: GenieState) -> str:
    return ROUTES.get(state.get("current_intent", "GENERAL_QUESTION"), "general")


def build_graph():  # type: ignore[no-untyped-def]
    g = StateGraph(GenieState)
    g.add_node("parse", _node("parse"))
    g.add_node("resolve", _node("resolve"))
    for name, method in HANDLERS.items():
        g.add_node(name, _node(method))
        g.add_edge(name, END)
    g.add_edge(START, "parse")
    g.add_edge("parse", "resolve")
    g.add_conditional_edges("resolve", route, {v: v for v in set(ROUTES.values())})
    return g.compile()


GRAPH = build_graph()
