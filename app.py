"""CODE PET CLINIC: Dr. Pixel the code vet (Streamlit app)."""
import html
import json
import re
import time
from datetime import datetime
from pathlib import Path

import streamlit as st

from agent import (
    ALLOWED_CASES, MAX_MODEL_CALLS, MAX_TOOL_CALLS, TOOL_LABELS,
    GeminiModel, ModelError, run_quest,
)

ROOT = Path(__file__).resolve().parent
REPLAY_DIR = ROOT / "saved_runs"
DEFAULT_TASK = "Investigate this program and explain the most important result to a beginner."
PETS = {
    "calculator": {"name": "Calc", "icon": "🧮", "body": "#7fb8ff", "shade": "#4f8bd6", "about": "a calculator"},
    "task_counter": {"name": "Tally", "icon": "✅", "body": "#ffb36b", "shade": "#e08a3c", "about": "a task counter"},
    "average": {"name": "Avvy", "icon": "➗", "body": "#c59bff", "shade": "#9a6ee0", "about": "an average function"},
}
ERROR_HELP = {
    "no_key": "The clinic has no AI key configured. The app owner must add GEMINI_API_KEY in the app's Secrets.",
    "auth": "The AI service rejected the clinic's key. The app owner needs to replace it.",
    "quota": "Dr. Pixel used up the free AI quota for now. Wait a minute and try again, or watch a recorded visit.",
    "timeout": "The AI took too long to answer. Try again in a moment.",
    "not_found": "The configured AI model is not available. The app owner should change GEMINI_MODEL.",
    "unavailable": "The AI service is unreachable right now. Try again soon, or watch a recorded visit.",
    "bad_case": "That patient does not exist.",
}

st.set_page_config(page_title="Code Pet Clinic · Dr. Pixel", page_icon="🐾", layout="wide")

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Fredoka:wght@400;600&family=Press+Start+2P&display=swap');
h1, h2, h3, .fred { font-family: 'Fredoka', sans-serif !important; color: #7a2944 !important; }
h1 { font-size: 2.4rem !important; }
.pix { font-family: 'Press Start 2P', monospace; }
.device { margin: 0 auto; max-width: 330px; background: #f4b6c9; border: 4px solid #b0476b;
          border-radius: 48% 48% 44% 44% / 40% 40% 60% 60%; padding: 34px 26px 26px; text-align: center; }
.device-name { font-family: 'Press Start 2P', monospace; font-size: 0.6rem; color: #7a2944; margin-bottom: 10px; }
.screen { background: #d9e8c4; border: 3px solid #7a9a5a; border-radius: 10px; padding: 6px 6px 10px; overflow: hidden; }
.status { font-family: 'Press Start 2P', monospace; font-size: 0.52rem; line-height: 1.7; color: #3e5a2a; padding: 0 4px; }
.hearts { font-size: 1.15rem; letter-spacing: 2px; margin-top: 12px; min-height: 1.6rem; }
.hp { color: #e0457b; } .hf { filter: grayscale(0.2); }
.dev-btns { margin-top: 10px; } .dev-btns span { display: inline-block; width: 22px; height: 22px; border-radius: 50%;
          background: #b0476b; margin: 0 8px; }
.health-label { font-size: 0.85rem; color: #7a2944; margin-top: 4px; }
.banner { border-radius: 16px; padding: 14px 18px; margin: 6px 0 14px; font-family: 'Fredoka', sans-serif;
          font-size: 1.15rem; border: 3px solid; }
.sick { background: #ffe1e6; border-color: #e0457b; color: #8a1d40; }
.healthy { background: #e2f5dc; border-color: #4f9a4a; color: #24561f; }
.glitch { background: #fff1cf; border-color: #d99a1e; color: #7a520a; }
.replay { background: #efe4ff; border-color: #8a5ad6; color: #4b2a85; }
.cache { background: #e0f2ff; border-color: #3a8fd6; color: #1c4f7a; }
.meter { font-size: 0.85rem; color: #7a2944; margin: 2px 0; }
.meter b { letter-spacing: 1px; }
@keyframes bounce { 0%,100% { transform: translateY(0); } 50% { transform: translateY(-8px); } }
@keyframes wobble { 0%,100% { transform: rotate(-3deg); } 50% { transform: rotate(3deg); } }
@keyframes breathe { 0%,100% { transform: scale(1); } 50% { transform: scale(1.03); } }
@keyframes floatup { 0% { transform: translateY(0); opacity: 1; } 100% { transform: translateY(-40px); opacity: 0; } }
@keyframes crawl { 0%,100% { transform: translateX(0); } 50% { transform: translateX(26px); } }
@keyframes fall { 0% { transform: translateY(-30px); } 100% { transform: translateY(190px); } }
@keyframes blink { 0%,100% { opacity: 1; } 50% { opacity: 0.2; } }
.pet { transform-box: fill-box; transform-origin: center bottom; }
.m-healthy .pet { animation: bounce 0.9s ease-in-out infinite; }
.m-sick .pet { animation: wobble 1.6s ease-in-out infinite; }
.m-idle .pet, .m-closed .pet { animation: breathe 2.6s ease-in-out infinite; }
.m-glitch .pet { animation: wobble 0.5s steps(2) infinite; }
.float { transform-box: fill-box; animation: floatup 1.8s ease-out infinite; }
.float.d2 { animation-delay: 0.6s; } .float.d3 { animation-delay: 1.2s; }
.crawl { transform-box: fill-box; animation: crawl 2.2s ease-in-out infinite; }
.conf { transform-box: fill-box; animation: fall 2.4s linear infinite; }
.blink { animation: blink 1.2s steps(2) infinite; }
</style>
""", unsafe_allow_html=True)


# ------------------------------------------------------------ pixel pet ---
TOP = ["....OOOOOOOO....", "..OOBBBBBBBBOO..", ".OBBBBBBBBBBBBO.", "OBBBBBBBBBBBBBBO"]
FACES = {
    "healthy": ["OBBBEBBBBBBEBBBO", "OBBEBEBBBBEBEBBO", "OBBBBBBBBBBBBBBO", "OBCCBBMBBMBBCCBO", "OBBBBBBMMBBBBBBO"],
    "sick":    ["OBBBBBBBBBBBBBBO", "OBBEEEBBBBEEEBBO", "OBBUUBBBBBBUUBBO", "OBBBBBBBBBBBBBBO", "OBBBBBMBMBMBBBBO"],
    "idle":    ["OBBBBBBBBBBBBBBO", "OBBEEBBBBBBEEBBO", "OBBBBBBBBBBBBBBO", "OBCCBBBBBBBBCCBO", "OBBBBBBMMBBBBBBO"],
    "glitch":  ["OBBEEBBBBBBEEBBO", "OBBEEBBBBBBEEBBO", "OBBBBBBBBBBBBBBO", "OBBBBBBBBBBBBBBO", "OBBBBBMMMMBBBBBO"],
}
BOTTOM = ["OSBBBBBBBBBBBBSO", ".OSSBBBBBBBBSSO.", "..OOSSSSSSSSOO..", "...OOO....OOO..."]


def pet_svg(case_id, mood):
    pet = PETS[case_id]
    face = FACES["idle" if mood == "closed" else mood]
    rows = TOP + face + BOTTOM
    body, shade = (("#c3cfa3", "#a3b083") if mood == "sick" else (pet["body"], pet["shade"]))
    colors = {"O": "#3b1f2b", "B": body, "S": shade, "E": "#3b1f2b", "C": "#ff8fb1", "M": "#3b1f2b", "U": "#8aa0c8"}
    size, ox, oy = 11, 42, 24
    rects = "".join(
        f'<rect x="{ox + x * size}" y="{oy + y * size}" width="{size}" height="{size}" fill="{colors[c]}"/>'
        for y, row in enumerate(rows) for x, c in enumerate(row) if c != "."
    )
    extras = ""
    if mood == "healthy":
        heart = '<path d="M0 3h2V1h2v2h2V1h2v2h2v3H8v2H6v2H4V8H2V6H0z" fill="#e0457b"/>'
        extras += "".join(
            f'<g class="float {d}" transform="translate({x},{y}) scale(1.4)">{heart}</g>'
            for x, y, d in ((8, 70, ""), (226, 40, "d2"), (230, 112, "d3"))
        )
        extras += "".join(
            f'<rect class="conf" x="{x}" y="0" width="5" height="5" fill="{c}" style="animation-delay:{d}s"/>'
            for x, c, d in ((20, "#e0457b", 0), (70, "#4f9a4a", 0.7), (130, "#3a8fd6", 1.3),
                            (190, "#ffb36b", 0.4), (235, "#8a5ad6", 1.8))
        )
    elif mood == "sick":
        extras += '<path d="M232 44 l9 16 a9 9 0 1 1 -18 0z" fill="#6fb6ff"/>'
        extras += ('<g transform="translate(150,104)"><rect width="34" height="7" rx="3" fill="#fff" stroke="#3b1f2b"/>'
                   '<rect x="2" y="2" width="18" height="3" fill="#e0457b"/><circle cx="34" cy="3.5" r="5" fill="#e0457b"/></g>')
        extras += ('<g class="crawl" transform="translate(70,136)"><rect x="3" y="0" width="10" height="3" fill="#c0262d"/>'
                   '<rect x="0" y="3" width="16" height="8" fill="#e03a3a"/><rect x="-3" y="5" width="3" height="2" fill="#3b1f2b"/>'
                   '<rect x="16" y="5" width="3" height="2" fill="#3b1f2b"/><rect x="5" y="5" width="2" height="2" fill="#fff"/>'
                   '<rect x="10" y="5" width="2" height="2" fill="#fff"/></g>')
    elif mood == "idle":
        extras += ('<text class="float" x="222" y="52" font-family="Press Start 2P" font-size="14" fill="#3e5a2a">Z</text>'
                   '<text class="float d2" x="240" y="34" font-family="Press Start 2P" font-size="10" fill="#3e5a2a">z</text>')
    elif mood == "glitch":
        extras += '<text class="blink" x="226" y="64" font-family="Press Start 2P" font-size="24" fill="#d99a1e">?</text>'
    elif mood == "closed":
        extras += ('<g transform="translate(4,4)"><rect width="96" height="34" rx="4" fill="#fff8e7" stroke="#7a2944" stroke-width="2"/>'
                   '<text x="10" y="15" font-family="Press Start 2P" font-size="7" fill="#7a2944">CLINIC</text>'
                   '<text x="10" y="28" font-family="Press Start 2P" font-size="7" fill="#7a2944">CLOSED</text></g>')
    return (f'<svg viewBox="0 0 260 190" width="100%" class="m-{mood}" role="img" aria-label="{pet["name"]} is {mood}">'
            f'{extras}<g class="pet">{rects}</g></svg>')


def device_html(case_id, mood, status, counts=None):
    pet = PETS[case_id]
    hearts = label = ""
    if counts:
        total = counts["passed"] + counts["failed"] + counts["errors"]
        hearts = ("<span class='hp'>♥</span>" * counts["passed"]
                  + "<span class='hf'>💔</span>" * (counts["failed"] + counts["errors"]))
        if total:
            label = f"{counts['passed']} of {total} lab tests healthy"
    return (f"<div class='device'><div class='device-name'>{html.escape(pet['name'])} · {case_id}</div>"
            f"<div class='screen'>{pet_svg(case_id, mood)}<div class='status'>{html.escape(status)}</div></div>"
            f"<div class='hearts'>{hearts}</div><div class='health-label'>{label}</div>"
            f"<div class='dev-btns'><span></span><span></span><span></span></div></div>")


# ------------------------------------------------------------ helpers ---
def secret(name, default=""):
    try:
        return str(st.secrets.get(name, default))
    except Exception:  # no secrets file at all
        return default


def result_cache():
    """Reuse identical requests only within this visitor's own session."""
    return st.session_state.setdefault("visit_cache", {})


def minutes_ago(stamp):
    minutes = int((time.time() - float(stamp)) // 60)
    return "less than a minute ago" if minutes < 1 else f"{minutes} minute{'s' if minutes != 1 else ''} ago"


def clear_result():
    for key in ("result", "source", "cached_at"):
        st.session_state.pop(key, None)


def reset_clinic():
    clear_result()
    st.session_state["task"] = DEFAULT_TASK


def list_replays():
    return sorted(REPLAY_DIR.glob("*.json"), reverse=True) if REPLAY_DIR.exists() else []


def meter(label, used, total):
    filled = "▮" * (total - used) + "▯" * used
    return f"<div class='meter'>{label} <b>{filled}</b> {total - used}/{total} left</div>"


def step_title(step):
    if step.get("kind") in ("tool", "final") and step.get("action") in TOOL_LABELS:
        return TOOL_LABELS[step["action"]]
    return step.get("headline", "")


def report_counts(report):
    """Real passed/failed/error counts, read from pytest's own summary line."""
    counts = {"passed": 0, "failed": 0, "errors": 0}
    for number, word in re.findall(r"(\d+) (passed|failed|errors?)\b", report.get("summary_line", "")):
        counts["errors" if word.startswith("error") else word] = int(number)
    return counts


def mood_for(result):
    if not result:
        return "idle"
    report = result.get("report")
    if not report:
        return "closed" if result.get("error") else "glitch"
    return {"BOSS": "sick", "LEVEL_CLEAR": "healthy"}.get(report["verdict"], "glitch")


def status_for(result, name):
    if not result:
        return f"Zzz... {name} is waiting for a check-up"
    report = result.get("report")
    if not report:
        return "Clinic closed: the vet's AI brain is offline" if result.get("error") else "No lab results yet"
    counts = report_counts(report)
    return {
        "BOSS": f"{name} is sick: {counts.get('failed', 0) + counts.get('errors', 0)} lab test(s) failed",
        "LEVEL_CLEAR": f"{name} is healthy: all {counts.get('passed', 0)} lab tests passed",
        "GLITCH": "Lab machine glitch: no diagnosis (not a confirmed bug)",
        "NO_EVIDENCE": "No lab results yet: can't diagnose",
    }[report["verdict"]]


# ------------------------------------------------------------- sidebar ---
model_name = secret("GEMINI_MODEL", "gemini-3.5-flash")
with st.sidebar:
    st.markdown("### 🏥 Clinic info")
    st.caption(f"AI model: `{model_name}` (Google Gemini, free tier)")
    st.caption(f"Limits per visit: {MAX_TOOL_CALLS} tool uses, {MAX_MODEL_CALLS} AI replies.")

    st.markdown("### 📼 Replay a saved run")
    st.caption("For outages: shows an earlier recorded visit. It is never a fresh run.")
    replays = list_replays()
    if replays:
        chosen = st.selectbox("Recorded visits", replays, format_func=lambda p: p.stem)
        if st.button("📼 Watch recorded visit", use_container_width=True):
            st.session_state["result"] = json.loads(chosen.read_text())
            st.session_state["source"] = "replay"
            st.session_state.pop("cached_at", None)
    else:
        st.caption("No recorded visits yet.")

    with st.expander("📖 Clinic glossary"):
        st.markdown(
            "- **Lab test (unit test)**: a small program that checks one behavior: *given* inputs, *when* the function runs, *then* this result should happen.\n"
            "- **pytest**: the tool that runs Python tests and reports which passed or failed.\n"
            "- **Assertion**: the line in a test that compares the actual result with the expected one (`assert actual == expected`).\n"
            "- **Exit code**: a number pytest returns. 0 = all tests passed, 1 = some tests failed, other numbers = the tests could not run properly.\n"
            "- **Health rule (requirement)**: a written rule saying what the program must do.\n"
            "- **Sick**: a supplied test failed against a written rule. That is a confirmed defect.\n"
            "- **Healthy**: every supplied test passed. That does *not* prove the program is perfect.\n"
            "- **Lab glitch**: the testing tool itself had a problem. That is *not* proof of a bug."
        )
    with st.expander("🧠 How Dr. Pixel works"):
        st.markdown(
            "1. The AI chooses a step: read the chart, or run the lab tests.\n"
            "2. **This app** runs the real tool and sends the result back to the AI.\n"
            "3. The AI decides the next step from that evidence.\n"
            "4. The pet's hearts, the test status, and the output excerpt come from the real tool result, not from the AI's words."
        )

# ------------------------------------------------------------- header ---
st.title("🐾 Code Pet Clinic")
st.markdown("<span class='fred' style='font-size:1.1rem'>with <b>Dr. Pixel</b>, your friendly code vet (a Bug Detective)</span>",
            unsafe_allow_html=True)
st.write(
    "Dr. Pixel gives a small classroom Python program a check-up by reading its written requirements and running its real tests. "
    "She then explains, in plain language, whether the evidence shows the program is \"sick\" (it breaks a requirement) and what to check next."
)

if "task" not in st.session_state:
    st.session_state["task"] = DEFAULT_TASK

col_pet, col_task = st.columns([1, 2])
with col_pet:
    case_id = st.radio(
        "🐶 Choose a patient (bundled example)", ALLOWED_CASES, key="case_id", on_change=clear_result,
        format_func=lambda c: f"{PETS[c]['icon']} {PETS[c]['name']} · {c}" + (" (bonus)" if c == "average" else ""),
    )
with col_task:
    task = st.text_area("📝 Owner's request (you can edit this)", key="task", height=90)

b1, b2, b3 = st.columns([1.2, 1, 2])
start = b1.button("🩺 Run my buddy", type="primary", use_container_width=True)
b2.button("↺ Reset", on_click=reset_clinic, use_container_width=True)
fresh = b3.checkbox("Force a fresh run (skip reuse of an identical earlier request)")

# ---------------------------------------------------------------- run ---
if start:
    clear_result()
    cache_key = (case_id, task.strip(), model_name)
    cache = result_cache()
    if not fresh and cache_key in cache:
        st.session_state["result"], st.session_state["cached_at"] = cache[cache_key]
        st.session_state["source"] = "cache"
    else:
        with st.status(f"🩺 Dr. Pixel is examining {PETS[case_id]['name']}...", expanded=True) as status:
            def show_step(step, _result):
                st.write(f"**Step {step['turn']}:** {step_title(step)}")
            try:
                model = GeminiModel(secret("GEMINI_API_KEY"), model_name)
                result = run_quest(case_id, task, model, on_step=show_step)
            except ModelError as error:
                result = {"case_id": case_id, "task": task, "model": model_name, "steps": [],
                          "model_calls": 0, "tool_calls": 0, "status": "error",
                          "error": {"kind": error.kind, "message": str(error)}, "report": None,
                          "started_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
            label = {"complete": "🏁 Check-up complete!", "error": "🚪 Check-up stopped by an error",
                     "incomplete": "⌛ Visit ended early"}.get(result["status"], "Visit over")
            status.update(label=label, state="error" if result["status"] == "error" else "complete",
                          expanded=False)
        st.session_state["result"] = result
        st.session_state["source"] = "live"
        if result["status"] == "complete":
            cache[cache_key] = (result, time.time())

# ------------------------------------------------------------- display ---
result = st.session_state.get("result")
source = st.session_state.get("source")
if result and source != "replay" and result.get("case_id") != case_id:
    result = None  # never show one patient's evidence under another patient

shown_case = result["case_id"] if result else case_id
pet_name = PETS[shown_case]["name"]
report = (result or {}).get("report")

if result and source == "replay":
    st.markdown(
        f"<div class='banner replay'>📼 RECORDED VISIT, NOT LIVE. Recorded "
        f"{html.escape(str(result.get('saved_at', result.get('started_at'))))} for {shown_case}. "
        "No AI and no tests ran just now.</div>", unsafe_allow_html=True)
elif result and source == "cache":
    st.markdown(
        f"<div class='banner cache'>♻️ You asked the same thing {minutes_ago(st.session_state.get('cached_at', time.time()))}. "
        "Showing that visit's result again without new AI calls. Tick 'Force a fresh run' for a new one.</div>",
        unsafe_allow_html=True)

left, right = st.columns([1, 1.5], gap="large")
with left:
    st.markdown(device_html(shown_case, mood_for(result), status_for(result, pet_name),
                            report_counts(report) if report else None), unsafe_allow_html=True)
    if result:
        st.markdown(meter("🔋 Tool energy", result["tool_calls"], MAX_TOOL_CALLS)
                    + meter("🧠 AI replies", result["model_calls"], MAX_MODEL_CALLS), unsafe_allow_html=True)

with right:
    if not result:
        st.markdown("### 👋 Welcome to the clinic")
        st.markdown(
            f"{PETS[case_id]['icon']} **{PETS[case_id]['name']}** is {PETS[case_id]['about']}. "
            "Choose a patient, check the owner's request, and press **🩺 Run my buddy**. "
            "Dr. Pixel will read the chart, run the real lab tests, and explain what she finds.")
    else:
        if result.get("error"):
            st.markdown(
                f"<div class='banner glitch'>🚪 Clinic closed: Dr. Pixel lost connection to her AI brain.<br>"
                f"{html.escape(ERROR_HELP.get(result['error']['kind'], ''))}</div>", unsafe_allow_html=True)
            st.caption(f"Technical detail: {result['error']['message'].rstrip('.')}. This is a problem with the AI service, "
                       "not evidence about the program. No test result was invented.")
            if list_replays():
                st.info("📼 You can watch an honestly labeled recorded visit from the sidebar.")
        if report:
            verdict = report["verdict"]
            banners = {
                "BOSS": ("sick", f"🤒 {pet_name} is sick: a supplied lab test failed against a written rule."),
                "LEVEL_CLEAR": ("healthy", f"🎉 {pet_name} is healthy: all supplied lab tests passed. (That does not prove the code is perfect.)"),
                "GLITCH": ("glitch", "⚠️ Lab machine glitch: the tests could not run properly. This is NOT a confirmed bug."),
                "NO_EVIDENCE": ("glitch", "⚠️ No lab results: the tests were never run, so nothing can be concluded."),
            }
            cls, text = banners[verdict]
            st.markdown(f"<div class='banner {cls}'>{text}</div>", unsafe_allow_html=True)
            if result["status"] != "complete":
                st.warning("Dr. Pixel did not finish her report. Only the real evidence the tools returned is shown.")

            pixel = report.get("pixel") or {}
            st.markdown("### 🔬 Lab evidence (observed)")
            with st.container(border=True):
                st.markdown(f"**Patient:** `{report['case_id']}`")
                if pixel.get("relevant_requirement"):
                    st.markdown(f"**Health rule:** {pixel['relevant_requirement']}")
                st.markdown(f"**Lab result:** `{report['test_status']}` · exit code `{report['exit_code']}`"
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

            st.markdown("### 🩺 Dr. Pixel explains")
            if pixel:
                st.markdown(f"**Finding:** {pixel.get('main_finding', '')}")
                st.markdown(pixel.get("beginner_explanation", ""))
                if pixel.get("evidence_quote"):
                    st.markdown(f"**Quoted evidence:** `{pixel['evidence_quote']}`")
            else:
                st.caption("No explanation: Dr. Pixel did not finish.")

            st.markdown("### 💊 Treatment ideas (suggestions, not facts)")
            with st.container(border=True):
                if pixel.get("strategy_guide"):
                    st.markdown(f"💡 {pixel['strategy_guide']}")
                if pixel.get("next_step"):
                    st.markdown(f"**Next step:** {pixel['next_step']}")
                st.markdown(f"**⚠️ Limitation:** {pixel.get('limitation') or 'The supplied tests only cover what they check.'}")
                st.caption("The developer decides whether the rule is right and which change is acceptable. "
                           "Dr. Pixel never edits code or tests.")

if result and result["steps"]:
    st.markdown("### 📓 Visit log (what Dr. Pixel did, step by step)")
    for step in result["steps"]:
        with st.container(border=True):
            st.markdown(f"**Step {step['turn']} · {step_title(step)}**")
            if step.get("reason"):
                st.markdown(f"🗨️ *Why:* {step['reason']}")
            obs = step.get("observation")
            if obs and step.get("action") == "run_checks":
                if "tool_error" in obs:
                    st.markdown(f"📥 *Tool result:* ⚠️ tool failed to start: `{obs['tool_error']}`")
                else:
                    st.markdown(f"📥 *Tool result:* status **{obs.get('status')}**, exit code **{obs.get('exit_code', 'n/a')}**")
                    with st.expander("Show real pytest output"):
                        st.code(obs.get("output", ""), language="text")
            elif obs:
                reqs = obs.get("requirements", [])
                st.markdown(f"📥 *Tool result:* read {len(reqs)} written requirements, the source code, and the tests.")
                with st.expander("Show the patient's chart"):
                    st.markdown("**Requirements**\n" + "\n".join(f"- {r}" for r in reqs))
                    st.code(obs.get("source_code", ""), language="python")
                    st.code(obs.get("test_code", ""), language="python")
            elif step.get("result"):
                st.markdown(f"📥 {step['result']}")
            if step.get("raw"):
                st.code(step["raw"], language="text")
            if step.get("next"):
                st.markdown(f"➡️ *Next:* {step['next']}")

if result and source == "live" and report:
    st.divider()
    saved = dict(result, saved_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"), replay=True)
    c1, c2 = st.columns(2)
    if c1.button("💾 Save this visit as a replay"):
        REPLAY_DIR.mkdir(exist_ok=True)
        name = f"{result['case_id']}_{datetime.now():%Y%m%d_%H%M%S}.json"
        (REPLAY_DIR / name).write_text(json.dumps(saved, indent=2))
        st.success(f"Saved saved_runs/{name}. Upload it to GitHub so the public app has it.")
    c2.download_button("⬇️ Download visit (JSON)", json.dumps(saved, indent=2),
                       file_name=f"{result['case_id']}_visit.json", mime="application/json")
