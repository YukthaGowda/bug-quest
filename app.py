"""BUG QUEST: Pixel the 8-bit Bug Detective (Streamlit app)."""
import html
import json
from datetime import datetime
from pathlib import Path

import streamlit as st

from agent import (
    ALLOWED_CASES, MAX_MODEL_CALLS, MAX_TOOL_CALLS,
    GeminiModel, ModelError, run_quest,
)

ROOT = Path(__file__).resolve().parent
REPLAY_DIR = ROOT / "saved_runs"
DEFAULT_TASK = "Investigate this program and explain the most important result to a beginner."
LEVEL_NAMES = {
    "calculator": "LEVEL 1 · calculator",
    "task_counter": "LEVEL 2 · task_counter",
    "average": "BONUS LEVEL · average",
}
ERROR_HELP = {
    "no_key": "The server has no AI key configured. The app owner must add GEMINI_API_KEY in the app's Secrets.",
    "auth": "The AI service rejected the server's key. The app owner needs to replace it.",
    "quota": "Pixel used up the free AI quota for now. Wait a minute and try again, or watch a saved replay.",
    "timeout": "The AI took too long to answer. Try again in a moment.",
    "not_found": "The configured AI model is not available. The app owner should change GEMINI_MODEL.",
    "unavailable": "The AI service is unreachable right now. Try again soon, or watch a saved replay.",
    "bad_case": "That level does not exist.",
}

st.set_page_config(page_title="Bug Quest · Pixel the Bug Detective", page_icon="👾", layout="wide")

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Press+Start+2P&display=swap');
.pixel, h1, h2, h3 { font-family: 'Press Start 2P', monospace !important; letter-spacing: 1px; }
h1 { color: #39ff14; text-shadow: 3px 3px 0 #ff2fd6; font-size: 2rem !important; }
h2, h3 { color: #ffe44d; font-size: 0.95rem !important; line-height: 1.6 !important; }
.banner { border: 4px solid; padding: 14px 18px; margin: 8px 0 14px 0; font-family: 'Press Start 2P', monospace;
          font-size: 0.85rem; line-height: 1.8; box-shadow: 6px 6px 0 #000; }
.boss  { border-color: #ff3b3b; background: #2a0b0b; color: #ff8a8a; }
.clear { border-color: #39ff14; background: #0b2a10; color: #9dff8a; }
.glitch{ border-color: #ffb020; background: #2a1f0b; color: #ffd27a; }
.replay{ border-color: #ff2fd6; background: #2a0b25; color: #ff9cf0; }
.cache { border-color: #4dd2ff; background: #0b1f2a; color: #9be6ff; }
.hud { font-family: 'Press Start 2P', monospace; font-size: 0.7rem; line-height: 2.2; }
.on  { color: #ffe44d; } .off { color: #444; }
.tag { display:inline-block; padding:2px 8px; border:2px solid #4dd2ff; color:#4dd2ff;
       font-family:'Press Start 2P', monospace; font-size:0.6rem; margin-right:6px; }
</style>
""", unsafe_allow_html=True)


# ------------------------------------------------------------ helpers ---
def secret(name, default=""):
    try:
        return str(st.secrets.get(name, default))
    except Exception:  # no secrets file at all
        return default


@st.cache_resource
def result_cache():
    return {}


def reset_game():
    for key in ("result", "source", "cached_at"):
        st.session_state.pop(key, None)
    st.session_state["task"] = DEFAULT_TASK


def on_level_change():
    for key in ("result", "source", "cached_at"):
        st.session_state.pop(key, None)


def list_replays():
    if not REPLAY_DIR.exists():
        return []
    return sorted(REPLAY_DIR.glob("*.json"), reverse=True)


def meter(label, used, total):
    blocks = "".join(
        f"<span class='{'off' if i < used else 'on'}'>█</span>" for i in range(total)
    )
    return f"{label} {blocks} {total - used}/{total} left"


def esc(text):
    return html.escape(str(text or ""))


# ------------------------------------------------------------- sidebar ---
model_name = secret("GEMINI_MODEL", "gemini-3.5-flash")
with st.sidebar:
    st.markdown("### 🕹️ CONTROLS")
    st.caption(f"AI model: `{model_name}` (Google Gemini, free tier)")
    st.caption(f"Limits per quest: {MAX_TOOL_CALLS} tool uses, {MAX_MODEL_CALLS} AI replies.")

    st.markdown("### 📼 REPLAY A SAVED RUN")
    st.caption("For outages: shows an earlier recorded quest. It is never a fresh run.")
    replays = list_replays()
    if replays:
        chosen = st.selectbox("Saved runs", replays, format_func=lambda p: p.stem)
        if st.button("📼 Watch replay", use_container_width=True):
            st.session_state["result"] = json.loads(chosen.read_text())
            st.session_state["source"] = "replay"
            st.session_state.pop("cached_at", None)
    else:
        st.caption("No saved runs yet.")

    with st.expander("❓ Item descriptions (glossary)"):
        st.markdown(
            "- **Test**: a small program that checks one behavior: *given* inputs, *when* the function runs, *then* this result should happen.\n"
            "- **pytest**: the tool that runs Python tests and reports which passed or failed.\n"
            "- **Assertion**: the line in a test that compares the actual result with the expected one (`assert actual == expected`).\n"
            "- **Exit code**: a number pytest returns. 0 = all tests passed, 1 = some tests failed, other numbers = the tests could not run properly.\n"
            "- **Requirement**: a written rule saying what the program must do.\n"
            "- **Boss**: Pixel's word for a requirement the code does not meet, proven by a failing test.\n"
            "- **Glitch**: the testing tool itself had a problem. That is *not* proof of a bug."
        )
    with st.expander("🧠 How Pixel works"):
        st.markdown(
            "1. The AI chooses a move (scan the level, or run the tests).\n"
            "2. **This app** runs the real tool and sends the result back to the AI.\n"
            "3. The AI decides the next move from that evidence.\n"
            "4. The report's test status and output excerpt are copied from the real tool result, not written by the AI."
        )

# ---------------------------------------------------------- title screen ---
st.title("👾 BUG QUEST")
st.markdown("<span class='pixel' style='color:#ff2fd6;font-size:0.8rem'>STARRING PIXEL, YOUR 8-BIT BUG DETECTIVE</span>",
            unsafe_allow_html=True)
st.write(
    "Pixel investigates a small classroom Python program by reading its written requirements and running its real tests. "
    "She then explains, in plain language, whether the evidence shows a \"boss\" (a requirement the code breaks) and what to check next."
)

if "task" not in st.session_state:
    st.session_state["task"] = DEFAULT_TASK

col_level, col_task = st.columns([1, 2])
with col_level:
    case_id = st.selectbox("🗺️ SELECT LEVEL", ALLOWED_CASES, format_func=LEVEL_NAMES.get,
                           key="case_id", on_change=on_level_change)
with col_task:
    task = st.text_area("📝 MISSION ORDERS (you can edit this)", key="task", height=80)

b1, b2, b3 = st.columns([1, 1, 2])
start = b1.button("▶ START QUEST", type="primary", use_container_width=True)
b2.button("↺ NEW GAME (Reset)", on_click=reset_game, use_container_width=True)
fresh = b3.checkbox("Force a fresh run (skip reuse of an identical earlier request)")

# ---------------------------------------------------------------- run ---
if start:
    for key in ("result", "source", "cached_at"):
        st.session_state.pop(key, None)
    cache_key = (case_id, task.strip(), model_name)
    cache = result_cache()
    if not fresh and cache_key in cache:
        st.session_state["result"], st.session_state["cached_at"] = cache[cache_key]
        st.session_state["source"] = "cache"
    else:
        with st.status("🎮 Pixel is on the quest...", expanded=True) as status:
            def show_step(step, _result):
                st.write(f"**Turn {step['turn']}:** {step.get('headline', '')}")
            try:
                model = GeminiModel(secret("GEMINI_API_KEY"), model_name)
                result = run_quest(case_id, task, model, on_step=show_step)
            except ModelError as error:
                result = {"case_id": case_id, "task": task, "model": model_name, "steps": [],
                          "model_calls": 0, "tool_calls": 0, "status": "error",
                          "error": {"kind": error.kind, "message": str(error)}, "report": None,
                          "started_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
            label = {"complete": "🏁 Quest complete!", "error": "💥 Quest stopped by an error",
                     "incomplete": "⌛ Quest ended early"}.get(result["status"], "Quest over")
            status.update(label=label, state="error" if result["status"] == "error" else "complete",
                          expanded=False)
        st.session_state["result"] = result
        st.session_state["source"] = "live"
        if result["status"] == "complete":
            cache[cache_key] = (result, datetime.now().strftime("%H:%M:%S"))

# ------------------------------------------------------------- display ---
result = st.session_state.get("result")
source = st.session_state.get("source")

if result and source != "replay" and result.get("case_id") != case_id:
    result = None  # never show one level's evidence under another level

if result:
    if source == "replay":
        st.markdown(
            f"<div class='banner replay'>📼 REPLAY MODE: RECORDED GAME, NOT LIVE.<br>"
            f"Recorded {esc(result.get('saved_at', result.get('started_at')))} on level "
            f"'{esc(result['case_id'])}'. No AI and no tests ran just now.</div>", unsafe_allow_html=True)
    elif source == "cache":
        st.markdown(
            f"<div class='banner cache'>♻️ SAME REQUEST AS A RUN AT {esc(st.session_state.get('cached_at'))}.<br>"
            "Showing that run's result without new AI calls. Tick 'Force a fresh run' for a new one.</div>",
            unsafe_allow_html=True)

    st.markdown(
        f"<div class='hud'>{meter('⚡ ENERGY', result['tool_calls'], MAX_TOOL_CALLS)}<br>"
        f"{meter('🧠 AI BRAIN', result['model_calls'], MAX_MODEL_CALLS)}</div>", unsafe_allow_html=True)

    if result.get("error"):
        kind = result["error"]["kind"]
        st.markdown(
            f"<div class='banner glitch'>💥 GAME OVER: Pixel lost connection to her AI brain.<br>"
            f"{esc(ERROR_HELP.get(kind, ''))}</div>", unsafe_allow_html=True)
        st.caption(f"Technical detail: {result['error']['message']}. This is a problem with the AI service, "
                   "not evidence about the program. No test result was invented.")
        if list_replays():
            st.info("📼 Insert coin: you can watch an honestly labeled saved replay from the sidebar.")

    st.subheader("📓 QUEST LOG")
    for step in result["steps"]:
        with st.container(border=True):
            st.markdown(f"**TURN {step['turn']} · {step.get('headline', '')}**")
            if step.get("reason"):
                st.markdown(f"🗨️ *Why:* {step['reason']}")
            obs = step.get("observation")
            if obs:
                if step.get("action") == "run_checks":
                    if "tool_error" in obs:
                        st.markdown(f"📥 *Tool result:* ⚠️ tool failed to start: `{obs['tool_error']}`")
                    else:
                        st.markdown(f"📥 *Tool result:* status **{obs.get('status')}**, exit code "
                                    f"**{obs.get('exit_code', 'n/a')}**")
                        with st.expander("Show real pytest output"):
                            st.code(obs.get("output", ""), language="text")
                else:
                    reqs = obs.get("requirements", [])
                    st.markdown(f"📥 *Tool result:* read {len(reqs)} written requirements, the source code, and the tests.")
                    with st.expander("Show what Pixel read"):
                        st.markdown("**Requirements**\n" + "\n".join(f"- {r}" for r in reqs))
                        st.code(obs.get("source_code", ""), language="python")
                        st.code(obs.get("test_code", ""), language="python")
            elif step.get("result"):
                st.markdown(f"📥 {step['result']}")
            if step.get("raw"):
                st.code(step["raw"], language="text")
            if step.get("next"):
                st.markdown(f"➡️ *Next:* {step['next']}")

    report = result.get("report")
    if report:
        st.subheader("📜 QUEST REPORT")
        verdict = report["verdict"]
        banners = {
            "BOSS": ("boss", "👹 BOSS FOUND! A supplied test failed against a written requirement."),
            "LEVEL_CLEAR": ("clear", "🏆 LEVEL CLEAR: all supplied checks passed. (That does not prove the code is perfect.)"),
            "GLITCH": ("glitch", "⚠️ GLITCH: the test tool could not run properly. This is NOT a confirmed bug."),
            "NO_EVIDENCE": ("glitch", "⚠️ NO TEST EVIDENCE: the tests were never run, so nothing can be concluded."),
        }
        cls, text = banners[verdict]
        st.markdown(f"<div class='banner {cls}'>{text}</div>", unsafe_allow_html=True)
        if result["status"] != "complete":
            st.warning("Pixel did not finish her report. Only the real evidence the tools returned is shown.")

        left, right = st.columns(2)
        pixel = report.get("pixel") or {}
        with left:
            st.markdown("### 📜 LOOT: OBSERVED EVIDENCE")
            st.markdown(f"**Level:** `{report['case_id']}`")
            if pixel.get("relevant_requirement"):
                st.markdown(f"**Relevant requirement:** {pixel['relevant_requirement']}")
            st.markdown(f"**Test status:** `{report['test_status']}` · exit code `{report['exit_code']}`"
                        + (f" · {report['summary_line']}" if report.get("summary_line") else ""))
            if report.get("command"):
                st.markdown(f"**Command:** `{report['command']}`")
            if report.get("excerpt"):
                st.markdown("**Real test output excerpt:**")
                st.code(report["excerpt"], language="text")
            if report["evidence_checks"]:
                st.markdown("**🛡️ Evidence guard (checked by the app):**")
                for check in report["evidence_checks"]:
                    st.markdown(("✅ " if check["ok"] else "⚠️ ") + check["text"])
        with right:
            st.markdown("### 🎙️ PIXEL EXPLAINS")
            if pixel:
                st.markdown(f"**Finding:** {pixel.get('main_finding', '')}")
                st.markdown(pixel.get("beginner_explanation", ""))
                if pixel.get("evidence_quote"):
                    st.markdown(f"**Pixel's quote:** `{pixel['evidence_quote']}`")
            else:
                st.caption("No explanation: Pixel did not finish.")
            st.markdown("### 🗺️ STRATEGY GUIDE (SUGGESTIONS, NOT FACTS)")
            if pixel.get("strategy_guide"):
                st.markdown(f"💡 {pixel['strategy_guide']}")
            if pixel.get("next_step"):
                st.markdown(f"**Next step:** {pixel['next_step']}")
            st.markdown(f"**⚠️ Limitation:** {pixel.get('limitation') or 'Passing or failing the supplied tests only covers what those tests check.'}")
            st.caption("The developer decides whether the requirement is right and which change is acceptable. Pixel never edits code or tests.")

    if source == "live" and result.get("report"):
        st.divider()
        saved = dict(result, saved_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"), replay=True)
        c1, c2 = st.columns(2)
        if c1.button("💾 Save this run as a replay"):
            REPLAY_DIR.mkdir(exist_ok=True)
            name = f"{result['case_id']}_{datetime.now():%Y%m%d_%H%M%S}.json"
            (REPLAY_DIR / name).write_text(json.dumps(saved, indent=2))
            st.success(f"Saved saved_runs/{name}. Commit it to GitHub so the public app has it.")
        c2.download_button("⬇️ Download run (JSON)", json.dumps(saved, indent=2),
                           file_name=f"{result['case_id']}_run.json", mime="application/json")
else:
    st.info("Choose a level, check the mission orders, and press ▶ START QUEST.")
