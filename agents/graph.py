from langgraph.graph import StateGraph, END
from langgraph.pregel._retry import RetryPolicy

from agents.state import AgentState

from agents.nodes import (
    router_node,
    planner_node,
    codegen_node,
    patch_node
)

def should_run_codegen(state):
    return "end" if state.get("stop") else "codegen"

def build_graph():

    graph = StateGraph(AgentState)

    retry_policy = RetryPolicy(
        max_attempts=6,
        backoff_factor=2
    )

    

    graph.add_node(
        "router",
        router_node,
        retry_policy=retry_policy
    )

    graph.add_node(
        "planner",
        planner_node,
        retry_policy=retry_policy
    )

    graph.add_node(
        "codegen",
        codegen_node,
        retry_policy=retry_policy
    )

    graph.add_node(
        "patch",
        patch_node,
        retry_policy=retry_policy
    )

    

    graph.set_entry_point("router")

    

    def route_decision(state: AgentState):

        tool = state.get("tool")

        if tool == "planner_tool":
            return "planner"

        if tool == "patch_tool":
            return "patch"

        if tool == "codegen_tool":
            return "codegen"

        # fallback
        return "planner"

    graph.add_conditional_edges(
        "router",
        route_decision,
        {
            "planner": "planner",
            "patch": "patch",
            "codegen": "codegen"
        }
    )

    

    graph.add_conditional_edges("planner", should_run_codegen, {"end": END, "codegen": "codegen"})

    # codegen finishes new chart
    graph.add_edge("codegen", END)

    
    graph.add_edge("patch", END)

    return graph.compile()