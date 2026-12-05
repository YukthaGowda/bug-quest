"""Code Pet Clinic agent controller.

The language model (Dr. Pixel) only *chooses* actions by replying with JSON.
This file validates each action, runs the real starter tools, sends the
observations back to the model, and enforces the quest limits.
"""
import json
import re
import time
from datetime import datetime
from pathlib import Path

from tools import TOOL_DESCRIPTIONS, inspect_case, run_checks

ROOT = Path(__file__).resolve().parent
MAX_TOOL_CALLS = 4   # "energy"
MAX_MODEL_CALLS = 5  # "brain power"
ALLOWED_CASES = ("calculator", "task_counter", "average")
TOOLS = {"inspect_case": inspect_case, "run_checks": run_checks}
REQUIRED_EVIDENCE = ("inspect_case", "run_checks")
TOOL_LABELS = {
    "inspect_case": "📋 Read the patient's chart (inspect_case)",
    "run_checks": "🧪 Run the lab tests (run_checks)",
    "final_answer": "🩺 Write the vet report (final_answer)",
}


class ModelError(Exception):
    """A problem talking to the AI model (not a problem with the sample code)."""

    def __init__(self, kind, message):
        super().__init__(message)
        self.kind = kind  # no_key | auth | quota | timeout | unavailable | not_found


def load_system_prompt():
    return (ROOT / "system_prompt.txt").read_text()


# ---------------------------------------------------------------- model ---
class GeminiModel:
    """Thin wrapper around the Gemini API that turns failures into ModelError."""

    def __init__(self, api_key, model_name, timeout_seconds=60):
        if not api_key or "PASTE" in api_key:
            raise ModelError("no_key", "No Gemini API key is configured on the server.")
        from google import genai  # imported here so the app still loads without it

        self.model_name = model_name
        self._client = genai.Client(
            api_key=api_key,
            http_options={"timeout": timeout_seconds * 1000},
        )

    def generate(self, system_prompt, messages):
        from google.genai import errors, types

        contents = [
            types.Content(role=m["role"], parts=[types.Part(text=m["text"])])
            for m in messages
        ]
        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=0.2,
            response_mime_type="application/json",
        )
        for attempt in range(2):  # one polite retry for busy/quota errors
            try:
                reply = self._client.models.generate_content(
                    model=self.model_name, contents=contents, config=config
                )
                return reply.text or ""
            except errors.APIError as error:
                code = getattr(error, "code", None)
                if code in (429, 503) and attempt == 0:
                    time.sleep(6)
                    continue
                if code == 429:
                    raise ModelError("quota", "The free AI quota is used up for now (429).") from error
                if code in (401, 403) or (code == 400 and "api key" in str(error).lower()):
                    raise ModelError("auth", f"The AI service rejected the API key ({code}).") from error
                if code == 404:
                    raise ModelError("not_found", f"Model '{self.model_name}' is not available (404).") from error
                raise ModelError("unavailable", f"The AI service returned an error ({code}).") from error
            except Exception as error:  # network problems, timeouts
                name = type(error).__name__.lower()
                kind = "timeout" if "timeout" in name else "unavailable"
                raise ModelError(kind, f"Could not reach the AI service ({type(error).__name__}).") from error
        raise ModelError("unavailable", "The AI service did not answer.")


# --------------------------------------------------------------- parsing ---
def parse_action(text):
    """Extract the single JSON object Pixel is supposed to reply with."""
    cleaned = re.sub(r"^```(?:json)?|```$", "", (text or "").strip(), flags=re.M).strip()
    try:
        action = json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.S)
        if not match:
            raise ValueError("Reply was not JSON.")
        action = json.loads(match.group(0))
    if isinstance(action, list) and action:
        action = action[0]
    if not isinstance(action, dict) or "action" not in action:
        raise ValueError("JSON had no 'action' field.")
    return action


# -------------------------------------------------------------- evidence ---
def summary_line(output):
    for line in reversed((output or "").splitlines()):
        if re.search(r"\d+ (passed|failed|error|errors)\b", line) or "no tests ran" in line:
            return line.strip("= ").strip()
    return ""


def parse_counts(output):
    """Real passed/failed/error counts from pytest's summary line."""
    counts = {"passed": 0, "failed": 0, "errors": 0}
    for number, word in re.findall(r"(\d+) (passed|failed|errors?)\b", summary_line(output)):
        counts["errors" if word.startswith("error") else word] = int(number)
    return counts


def make_excerpt(output, max_lines=8):
    """A short, real excerpt: failing test lines, error lines, and the summary."""
    lines = (output or "").splitlines()
    keep = [l for l in lines if l.startswith(("FAILED", "ERROR", "E "))][: max_lines - 1]
    last = summary_line(output)
    if last:
        keep.append(last)
    return "\n".join(keep) if keep else "\n".join(lines[-max_lines:])


def classify(check):
    """Verdict decided by code from the real run_checks result, not by the model."""
    if check is None:
        return "NO_EVIDENCE"
    if "tool_error" in check or check.get("status") == "timeout":
        return "GLITCH"
    if check.get("status") == "passed":
        return "LEVEL_CLEAR"
    if check.get("exit_code") == 1:  # pytest: at least one test failed
        return "BOSS"
    return "GLITCH"  # 2-5: interrupted, internal error, usage error, no tests


def build_report(case_id, observations, final):
    inspect = observations.get("inspect_case") or {}
    check = observations.get("run_checks")
    verdict = classify(check)
    requirements = inspect.get("requirements", [])
    output = (check or {}).get("output", "") or (check or {}).get("tool_error", "")
    report = {
        "case_id": case_id,
        "verdict": verdict,
        "requirements": requirements,
        "test_status": (check or {}).get("status", "not run"),
        "exit_code": (check or {}).get("exit_code"),
        "command": (check or {}).get("command", ""),
        "summary_line": summary_line(output),
        "excerpt": make_excerpt(output) if check else "",
        "counts": parse_counts(output),
        "pixel": final or {},
        "evidence_checks": [],
    }
    checks = report["evidence_checks"]
    if final:
        req = (final.get("relevant_requirement") or "").strip()
        checks.append({
            "ok": req in requirements,
            "text": "Rule quoted exactly from case_requirements.json"
            if req in requirements else "The rule Dr. Pixel quoted is not an exact written requirement",
        })
        quote = (final.get("evidence_quote") or "").strip()
        found = bool(quote) and quote in output
        checks.append({
            "ok": found,
            "text": "Evidence quote found in the real pytest output"
            if found else "Evidence quote NOT found word-for-word in the real output: treat it with care",
        })
        claimed = bool(final.get("defect_found", final.get("boss_found")))
        expected = verdict == "BOSS"
        if verdict in ("BOSS", "LEVEL_CLEAR"):
            checks.append({
                "ok": claimed == expected,
                "text": "Dr. Pixel's diagnosis matches the real lab result"
                if claimed == expected else
                "Dr. Pixel's diagnosis CONTRADICTS the real lab result, so the app shows the real result",
            })
    return report


# ------------------------------------------------------------------ loop ---
def mission_text(case_id, task):
    return (
        f"MISSION REQUEST FROM THE USER: {task.strip() or 'Investigate this program.'}\n"
        f"SELECTED CASE: {case_id}\n"
        f"LIMITS: at most {MAX_TOOL_CALLS} tool uses and {MAX_MODEL_CALLS} replies.\n"
        f"TOOLS (the app runs them for you):\n{json.dumps(TOOL_DESCRIPTIONS, indent=1)}\n"
        "Reply with exactly one JSON action."
    )


def run_quest(case_id, task, model, system_prompt=None, on_step=None):
    """Run one bounded investigation. Never raises for model problems: errors are recorded."""
    system_prompt = system_prompt or load_system_prompt()
    result = {
        "case_id": case_id,
        "task": task,
        "model": getattr(model, "model_name", "unknown"),
        "started_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "steps": [],
        "model_calls": 0,
        "tool_calls": 0,
        "status": "running",
        "error": None,
        "report": None,
    }
    observations = {}
    steps = result["steps"]

    def record(step):
        if steps and not steps[-1].get("next"):
            steps[-1]["next"] = step.get("headline", "")
        step["turn"] = len(steps) + 1
        steps.append(step)
        if on_step:
            on_step(step, result)

    if case_id not in ALLOWED_CASES:
        result.update(status="error", error={"kind": "bad_case", "message": f"Unsupported case '{case_id}'."})
        return result

    messages = [{"role": "user", "text": mission_text(case_id, task)}]
    final = None

    while result["model_calls"] < MAX_MODEL_CALLS:
        try:
            reply = model.generate(system_prompt, messages)
        except ModelError as error:
            result["error"] = {"kind": error.kind, "message": str(error)}
            record({"kind": "error", "headline": "🚪 Clinic closed: lost connection to Dr. Pixel's AI brain",
                    "reason": str(error), "next": "Quest stopped. No result was invented."})
            break
        result["model_calls"] += 1
        messages.append({"role": "model", "text": reply})

        try:
            action = parse_action(reply)
        except (ValueError, json.JSONDecodeError) as problem:
            record({"kind": "rejected", "headline": "❓ Dr. Pixel's reply was unreadable",
                    "reason": f"Malformed action: {problem}", "raw": reply[:400]})
            messages.append({"role": "user", "text": "Your reply was not one valid JSON action. Reply with exactly one JSON object as described."})
            continue

        name = action.get("action")
        reason = str(action.get("reason", ""))[:300]

        if name == "final_answer":
            missing = [t for t in REQUIRED_EVIDENCE if t not in observations]
            if missing:
                record({"kind": "rejected", "action": name, "reason": reason,
                        "headline": "🚫 Report refused: not enough evidence yet",
                        "result": f"Missing evidence from: {', '.join(missing)}"})
                messages.append({"role": "user", "text": f"REJECTED: you must use {', '.join(missing)} on '{case_id}' before final_answer."})
                continue
            final = action.get("report") if isinstance(action.get("report"), dict) else {}
            record({"kind": "final", "action": name, "reason": reason,
                    "headline": TOOL_LABELS[name], "next": "🏁 Check-up complete: report below."})
            break

        if name not in TOOLS:
            record({"kind": "rejected", "action": str(name), "reason": reason,
                    "headline": f"🚫 Unknown move '{name}' blocked"})
            messages.append({"role": "user", "text": f"REJECTED: '{name}' is not a tool. Use inspect_case, run_checks, or final_answer."})
            continue

        requested = action.get("case_id")
        if requested != case_id:
            record({"kind": "rejected", "action": name, "reason": reason,
                    "headline": f"🚫 Wrong patient '{requested}' blocked",
                    "result": f"Only '{case_id}' may be examined in this visit."})
            messages.append({"role": "user", "text": f"REJECTED: case_id must be '{case_id}'."})
            continue

        if name in observations:
            record({"kind": "rejected", "action": name, "reason": reason,
                    "headline": f"🔁 Repeat test blocked: {name} was already used (no energy spent)",
                    "result": "Running the same tool again on the same patient gives the same result."})
            still_needed = [t for t in REQUIRED_EVIDENCE if t not in observations]
            hint = f"Use {', '.join(still_needed)} next." if still_needed else "You have all the evidence: reply with final_answer."
            messages.append({"role": "user", "text": f"REJECTED: you already have the {name} result above. {hint}"})
            continue

        if result["tool_calls"] >= MAX_TOOL_CALLS:
            record({"kind": "rejected", "action": name, "reason": reason,
                    "headline": "🪫 Out of tool energy: tool not run"})
            messages.append({"role": "user", "text": "Energy is empty. Reply with final_answer now using the evidence you have."})
            continue

        try:
            observation = TOOLS[name](case_id)
        except Exception as error:  # the tool itself failed to start
            observation = {"case_id": case_id, "tool_error": f"{type(error).__name__}: {error}"}
        result["tool_calls"] += 1
        observations[name] = observation
        record({"kind": "tool", "action": name, "reason": reason,
                "headline": TOOL_LABELS[name], "observation": observation})
        energy = MAX_TOOL_CALLS - result["tool_calls"]
        replies = MAX_MODEL_CALLS - result["model_calls"]
        messages.append({"role": "user", "text": (
            f"OBSERVATION from {name}('{case_id}'):\n{json.dumps(observation)[:12000]}\n"
            f"Energy left: {energy}. Replies left: {replies}. Reply with your next JSON action."
        )})

    if final is not None:
        result["status"] = "complete"
    elif result["error"]:
        result["status"] = "error"
    else:
        result["status"] = "incomplete"
        record({"kind": "rejected", "headline": "⌛ Visit ended: move limit reached",
                "reason": f"Stopped after {result['model_calls']} replies and {result['tool_calls']} tool uses.",
                "next": "The report below shows only the real evidence gathered."})
    if steps and not steps[-1].get("next"):
        steps[-1]["next"] = "Quest stopped."
    if observations:
        result["report"] = build_report(case_id, observations, final)
    return result
