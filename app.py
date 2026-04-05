import streamlit as st
import pandas as pd
import json
import uuid
import os
from pathlib import Path
import traceback
import streamlit.components.v1 as components

from core.json_safe import to_json_safe
from core.data_cleaner import clean_dataframe
from core.profiler import profile_dataframe
from core.stat_adapters import compute_stats

from agents.graph import build_graph


st.set_page_config(layout="wide")
st.title("CSV → Highcharts (Conversational Visual Editor)")

BASE_DIR = Path(__file__).parent
STATIC_DIR = BASE_DIR / "static" / "export"

graph = build_graph()



HC_MODULES = [
    "highcharts.js",
    "highcharts-more.js",
    "highcharts-3d.js",
    "histogram-bellcurve.js",
    "accessibility.js",
    "solid-gauge.js",
    "treemap.js",
    "heatmap.js",
    "sankey.js",
    "networkgraph.js",
    "venn.js",
    "funnel.js",
    "funnel3d.js",
    "pyramid3d.js",
    "gantt.js",
    "wordcloud.js",
    "streamgraph.js",
    "timeline.js",
    "sunburst.js",
    "annotations.js",
    "annotations-advanced.js",
    "data.js",
    "drilldown.js",
    "stock.js",
    "map.js",
    "datagrid.js",
    "dashboards.js",
    "layout.js",
    "exporting.js",
    "export-data.js",
    "offline-exporting.js",
]



@st.cache_resource
def load_highcharts_bundle():

    parts = []
    missing = []

    for fname in HC_MODULES:

        fpath = STATIC_DIR / fname

        if fpath.exists():
            with open(fpath, encoding="utf-8") as f:
                parts.append(f.read())
        else:
            missing.append(fname)

    if missing:
        print("[WARN] Missing modules:", missing)

    return "\n".join(parts)




def init_state():

    defaults = {
        "visual_state": None,
        "version": 0,
        "visual_id": None,
        "last_data": None,
        "binding": None,
        "last_files": None,
        "patch_llm_debug": None,
        "last_tool": None
    }

    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


init_state()



def resolve_binding(chart_type, data_shape):

    if chart_type in {"pie", "funnel", "pyramid"}:
        return "named_points"

    if data_shape == "categorical_numeric":
        return "category_series"

    if data_shape == "time_series":
        return "datetime_series"

    if data_shape == "two_dimensional_numeric":
        return "xy_pairs"

    return "series_y"



def save_visual_version(visual_id, version, schema, files):

    base = os.path.join("generated", visual_id, f"v{version}")
    os.makedirs(base, exist_ok=True)

    with open(os.path.join(base, "visual_state.json"), "w") as f:
        json.dump(schema, f, indent=2)

    for name, content in files.items():
        with open(os.path.join(base, name), "w", encoding="utf-8") as f:
            f.write(content)

    return base



def render_chart(files):

    hc_bundle = load_highcharts_bundle()

    css = files.get("style.css", "")
    js = files.get("script.js", "")

    html = f"""
<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<style>
body {{ margin:0; padding:0; }}
#container {{ width:100%; height:580px; }}
{css}
</style>
</head>
<body>

<div id="container"></div>

<script>{hc_bundle}</script>

<script>
{js}
</script>

</body>
</html>
"""

    components.html(html, height=650, scrolling=True)



file = st.file_uploader("Upload CSV", type=["csv"])
query = st.text_input("Ask for a visualization")



if file and query:

    try:

        df = clean_dataframe(pd.read_csv(file))
        profile = profile_dataframe(df)

        state = {
            "query": query,
            "df": df,
            "profile": profile,
            "schema": st.session_state.visual_state,
            "files": st.session_state.last_files
        }

        result = graph.invoke(state)
        
        if result.get("stop"):
            tool_val = result.get("tool", "")
            if "::" in tool_val:
                error_msg = tool_val.split("::", 1)[1]
            else:
                error_msg = "Unknown planner error"

            if st.session_state.last_files:
                col1, col2 = st.columns([1, 1])
                with col1:
                    st.subheader("Router Decision")
                    st.write("planner_error")
                    st.error(error_msg)
                with col2:
                    render_chart(st.session_state.last_files)
            else:
                st.error(error_msg)
            st.stop()
       
        schema = result.get("schema")
        files = result.get("files")
        patch = result.get("patch")
        tool = result.get("tool")

        st.session_state.last_tool = tool

    
        if schema:
            st.session_state.visual_state = schema

        

        if tool == "planner_tool" and schema:

            binding = resolve_binding(
                schema["highcharts_type"],
                schema["data_shape"]
            )

            st.session_state.binding = binding

            DATA = compute_stats(
                schema["highcharts_type"],
                df,
                schema["data_mapping"],
                schema.get("aggregation"),
                binding
            )

            st.session_state.last_data = DATA

            if files and "script.js" in files:

                script = files["script.js"]

                if "const DATA" not in script:

                    files["script.js"] = (
                        "const DATA = "
                        + json.dumps(to_json_safe(DATA))
                        + ";\n\n"
                        + script
                    )

    
        if tool == "patch_tool":

            DATA = st.session_state.last_data

            if DATA and files and "script.js" in files:

                script = files["script.js"]

                if "const DATA" not in script:

                    files["script.js"] = (
                        "const DATA = "
                        + json.dumps(to_json_safe(DATA))
                        + ";\n\n"
                        + script
                    )

        

        if files:
            st.session_state.last_files = files

        if patch:
            st.session_state.patch_llm_debug = patch

        if st.session_state.visual_id is None:
            st.session_state.visual_id = str(uuid.uuid4())

        st.session_state.version += 1

        save_path = save_visual_version(
            st.session_state.visual_id,
            st.session_state.version,
            st.session_state.visual_state,
            st.session_state.last_files
        )

        files = st.session_state.last_files

        col1, col2 = st.columns([1, 1])

        

        with col1:

            st.subheader("Version")
            st.write(st.session_state.version)

            st.subheader("Router Decision")
            st.write(st.session_state.last_tool)

            st.subheader("Saved Location")
            st.write(save_path)

            if patch:
                st.subheader("Patch Diff")
                st.code(patch)

        

        with col2:

            render_chart(files)

    except Exception:

        st.error("SYSTEM TRACEBACK ↓↓↓")
        st.code(traceback.format_exc())
        raise