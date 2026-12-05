# Code Pet Clinic — Design Note

**Buddy name:** Dr. Pixel
**Main identity:** Bug Detective
**Theme:** Code Pet Clinic: each bundled program is a pixel-art "code pet", and Dr. Pixel is the friendly vet who gives it a check-up
**Intended user:** a beginner Python student who has a small program and its supplied tests, and wants to understand what the test results mean.

## Purpose (two sentences)
Dr. Pixel gives one bundled classroom Python program a check-up by reading its written requirements and running its supplied tests. She then explains, in beginner-friendly language, whether the real test evidence shows the program is "sick" (it breaks a written requirement) and what to check next.

## The two tools
| Tool | Input | Output | Clinic name |
|---|---|---|---|
| `inspect_case(case_id)` | `calculator`, `task_counter`, or `average` | written requirements, source code, test code | 📋 Read the patient's chart |
| `run_checks(case_id)` | same | status (`passed` / `not_passed` / `timeout`), exit code, command, real pytest output | 🧪 Run the lab tests |

The application, not the language model, executes both tools. The model only requests them.

## Workflow
1. The user selects a patient (case) and edits the owner's request (task), then clicks Run my buddy.
2. The app sends the model the system prompt, mission, case ID, and tool descriptions.
3. The model replies with one JSON action: `inspect_case`, `run_checks`, or `final_answer`.
4. The app validates the action (known tool, allowed case ID, matches the selected case). Invalid actions are rejected with a correction message.
5. The app executes the tool, records the real result in the Quest Log, and sends the observation back to the model.
6. Steps 3–5 repeat. Limits: at most 4 tool uses and 5 model calls per visit. Repeating a tool already used is blocked without spending energy.
7. A `final_answer` is accepted only after both tools have run for this case. Otherwise the app tells the model to gather the missing evidence.
8. The app shows the vet report. The pet's mood, its health hearts (one per real passed/failed test), the test status, and the output excerpt come directly from the recorded tool result, not from the model's wording.

## What the developer (human) must decide
- Whether the written requirement itself is correct (for example, should `divide` return 3.5 or 3?).
- Which code change is acceptable, and whether a refactor is allowed to change behavior.
- Whether the evidence really supports Pixel's finding. Passing supplied tests does not prove the program is correct.
- Pixel never edits code, tests, or requirements.

## How the personality affects presentation
Dr. Pixel uses gentle pet-clinic language ("check-up", "symptom", "healthy") and simple explanations; the pet looks sick, healthy, or confused based only on the real test result. The technical facts do not change: test names, numbers, exit status, and quoted output are always shown exactly as returned. Evidence (🔬 Lab evidence) and suggestions (💊 Treatment ideas) are displayed separately.

## Safety and honesty rules
- Only bundled cases can run; no visitor code is executed.
- A tool timeout or test-collection error is shown as a ⚠️ lab machine glitch, not as a defect.
- A replay of a saved run is labeled "RECORDED VISIT, NOT LIVE".
- Model errors (no key, quota, timeout, bad JSON) produce a friendly message, not a fake success.
