# Bug Quest — Design Note

**Buddy name:** Pixel
**Main identity:** Bug Detective
**Theme:** 8-bit retro arcade quest
**Intended user:** a beginner Python student who has a small program and its supplied tests, and wants to understand what the test results mean.

## Purpose (two sentences)
Pixel investigates one bundled classroom Python program by reading its written requirements and running its supplied tests. She then explains, in beginner-friendly language, whether the real test evidence shows a "boss" (a requirement the code does not meet) and what to check next.

## The two tools
| Tool | Input | Output | Arcade name |
|---|---|---|---|
| `inspect_case(case_id)` | `calculator`, `task_counter`, or `average` | written requirements, source code, test code | 🔍 Scan the level |
| `run_checks(case_id)` | same | status (`passed` / `not_passed` / `timeout`), exit code, command, real pytest output | ⚔️ Battle test |

The application, not the language model, executes both tools. The model only requests them.

## Workflow
1. The user selects a level (case) and edits the mission request (task).
2. The app sends the model the system prompt, mission, case ID, and tool descriptions.
3. The model replies with one JSON action: `inspect_case`, `run_checks`, or `final_answer`.
4. The app validates the action (known tool, allowed case ID, matches the selected case). Invalid actions are rejected with a correction message.
5. The app executes the tool, records the real result in the Quest Log, and sends the observation back to the model.
6. Steps 3–5 repeat. Limits: at most 4 tool uses (energy) and 5 model calls per quest.
7. A `final_answer` is accepted only after both tools have run for this case. Otherwise the app tells the model to gather the missing evidence.
8. The app shows the Quest Report. The test status and output excerpt come directly from the recorded tool result, not from the model's wording.

## What the developer (human) must decide
- Whether the written requirement itself is correct (for example, should `divide` return 3.5 or 3?).
- Which code change is acceptable, and whether a refactor is allowed to change behavior.
- Whether the evidence really supports Pixel's finding. Passing supplied tests does not prove the program is correct.
- Pixel never edits code, tests, or requirements.

## How the personality affects presentation
Pixel uses game language ("Boss spotted!", "Level clear!") and simple explanations. The technical facts do not change: test names, numbers, exit status, and quoted output are always shown exactly as returned. Evidence (📜 Loot) and suggestions (🗺️ Strategy Guide) are displayed separately.

## Safety and honesty rules
- Only bundled cases can run; no visitor code is executed.
- A tool timeout or test-collection error is shown as ⚠️ GLITCH, not as a defect.
- A Replay of a saved run is labeled "RECORDED GAME — NOT LIVE".
- Model errors (no key, quota, timeout, bad JSON) produce a friendly message, not a fake success.
