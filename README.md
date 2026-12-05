# 🐾 Code Pet Clinic: Dr. Pixel the code vet

A small AI agent for beginner programmers. Each bundled classroom Python program is a pixel-art "code pet". Dr. Pixel, a friendly code vet with the Bug Detective identity, reads the program's written requirements, runs its real pytest tests, and explains the most important result in plain language. The pet looks sick, healthy, or confused based only on the real test result, and its health hearts are the real passed and failed test counts.

**Live app:** _(add the public streamlit.app URL here)_

**How to try it:** choose a patient (`calculator` or `task_counter`), keep or edit the owner's request, and click **🩺 Run my buddy**. **↺ Reset** starts over.

## How it works
- `agent.py`: the bounded agent loop. The Gemini model replies with one JSON action at a time (`inspect_case`, `run_checks`, or `final_answer`). The app validates each action, runs the real tool, and sends the observation back. Limits: 4 tool uses and 5 model calls per quest. A report is only accepted after both tools have run.
- `tools.py`: the supplied starter tools (unchanged).
- `system_prompt.txt`: Dr. Pixel's purpose, tools, JSON format, and evidence rules.
- `app.py`: the Streamlit clinic interface (pixel-art pet, vet report, visit log, reset, replay of saved runs).
- `saved_runs/`: honestly labeled recorded runs for the **Replay a saved run** feature.
- `DESIGN_NOTE.md`: buddy design and workflow.

The report's test status and output excerpt are copied from the real `run_checks` result by the app, not written by the model. An "evidence guard" checks Dr. Pixel's quoted requirement, quoted output, and diagnosis against the real data.

## Run locally
```
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m streamlit run app.py
```
Put the model credential in `.streamlit/secrets.toml` (never committed):
```
GEMINI_API_KEY = "your-key"
GEMINI_MODEL = "gemini-3.5-flash"
```

Model: Google Gemini `gemini-3.5-flash` (free tier). The bundled sample cases and tests are unchanged; some tests are meant to fail.
