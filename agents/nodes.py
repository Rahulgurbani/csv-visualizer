from core.router_llm import route_query
from core.planner_llm import plan_visualization
from core.codegen_llm import generate_code
from core.codegen_validator import validate_codegen_output
from core.parser import parse_llm_output
from core.patch_llm import generate_patch, apply_patch

import numpy as np
import json



def router_node(state):

    query = state["query"]

    print("\n================ ROUTER NODE ================")
    print("USER QUERY:")
    print(query)
    print("=============================================\n")

    result = route_query(state)

    tool = result["tool"]
    args = result.get("args", {})

    print("ROUTER DECISION:")
    print(tool)
    print("=============================================\n")

    
    state["tool"] = tool

    return state




'''def planner_node(state):

    query = state["query"]
    profile = state["profile"]

    print("\n================ PLANNER NODE ================")
    print("PLANNER INPUT QUERY:")
    print(query)
    print("==============================================\n")

    plan = plan_visualization(
        query,
        profile,
        previous_state=state.get("schema")
    )

    print("PLANNER RAW OUTPUT:")
    print(json.dumps(plan, indent=2))
    print("==============================================\n")

    if plan.get("status") != "ok":

        print("[PLANNER WARNING]", plan.get("reason"))

        if state.get("schema"):
            print("[PLANNER] Using previous schema\n")
            return state

        raise ValueError(plan.get("reason", "Planner failed"))

    state["schema"] = plan["schema"]

    print("FINAL SCHEMA:")
    print(json.dumps(state["schema"], indent=2))
    print("==============================================\n")

    return state'''
def planner_node(state):

    query = state["query"]
    profile = state["profile"]

    print("\n================ PLANNER NODE ================")
    print("PLANNER INPUT QUERY:")
    print(query)
    print("==============================================\n")

    plan = plan_visualization(
        query,
        profile,
        previous_state=state.get("schema")
    )

    print("PLANNER RAW OUTPUT:")
    print(json.dumps(plan, indent=2))
    print("==============================================\n")

    # ❌ Planner detected incompatible request
    if plan.get("status") != "ok":

        reason = plan.get("reason", "Planner failed")

        print("[PLANNER ERROR]", reason)

        # propagate error to graph/app
        state["error"] = reason
        state["stop"] = True
        state["tool"]=f"planner_error::{reason}"
        return state

    # ✅ Valid schema
    state["schema"] = plan["schema"]

    print("FINAL SCHEMA:")
    print(json.dumps(state["schema"], indent=2))
    print("==============================================\n")

    return state



def codegen_node(state):
    if state.get("stop"):
        print("skiping because of plannar error")
        return state
    schema = state["schema"]

    print("\n================ CODEGEN NODE ================")
    print("CODEGEN INPUT SCHEMA:")
    print(json.dumps(schema, indent=2))
    print("==============================================\n")

    codegen_input = json.dumps({
        "visual_state": schema,
        "chart_type": schema.get("highcharts_type"),
        "data_shape": schema.get("data_shape")
    })

    code = generate_code(codegen_input)

    print("CODEGEN LLM OUTPUT:")
    print(code)
    print("==============================================\n")

    validate_codegen_output(code)

    files = parse_llm_output(code)

    print("PARSED FILES:")
    print(list(files.keys()))
    print("==============================================\n")

    state["files"] = files

    return state




def patch_node(state):

    files = state.get("files")
    query = state["query"]
    df = state.get("df")
    schema = state.get("schema")

    print("\n================ PATCH NODE ==================")

    if not files:
        print("[PATCH] No files available, skipping patch\n")
        return state

    print("ORIGINAL PATCH QUERY:")
    print(query)
    print("==============================================")

    q = query.lower()

    stat_value = None
    stat_type = None

    # detect statistics
    if any(k in q for k in ["average", "mean", "avg"]):
        stat_type = "mean"

    elif any(k in q for k in ["median", "50th"]):
        stat_type = "median"

    elif any(k in q for k in ["max", "maximum", "highest"]):
        stat_type = "max"

    elif any(k in q for k in ["min", "minimum", "lowest"]):
        stat_type = "min"

    # compute statistic
    if stat_type and df is not None and schema:

        mapping = schema.get("data_mapping", {})
        num_col = mapping.get("numeric_column") or mapping.get("y_column")

        if num_col and num_col in df.columns:

            series = df[num_col].dropna().astype(float)

            if stat_type == "mean":
                stat_value = float(series.mean())

            elif stat_type == "median":
                stat_value = float(series.median())

            elif stat_type == "max":
                stat_value = float(series.max())

            elif stat_type == "min":
                stat_value = float(series.min())

            print(f"[PATCH] Computed {stat_type}: {stat_value:.4f}")

            query = f"""
USER REQUEST:
{query}

Computed statistic:
{stat_type} = {stat_value:.4f}

Use this numeric value when generating the patch.
"""

    print("PATCH PROMPT:")
    print(query)
    print("==============================================")

    try:

        patch = generate_patch(
            files=files,
            instruction=query,
            schema=schema
        )

    except Exception as e:

        print("[PATCH ERROR] LLM patch generation failed:")
        print(e)

        patch = "NO_CHANGES"

    print("\nPATCH LLM OUTPUT:")
    print(patch)
    print("==============================================")

    if patch != "NO_CHANGES":

        try:
            print("[PATCH] Applying patch...\n")
            files = apply_patch(patch, files)

        except Exception as e:
            print("[PATCH ERROR] Patch application failed:")
            print(e)
            patch = "NO_CHANGES"

    else:
        print("[PATCH] No changes required\n")

    state["patch"] = patch
    state["files"] = files

    return state