---
name: setup
description: "Guided first-time setup for AI-driven 3D design: asks the person nine questions, one at a time (printer and bed size, margin, nozzle, CAD program, units, materials on hand, what needs their yes, where records live, who runs the steps), then writes their starter folder (config, design rules with their bed size, spec-table template, records) and a step-by-step plan. Use for 'set this up for me', 'help me start', 'configure my printer', or when there is no my-prints folder yet."
metadata:
  version: "0.1.0"
  model_hint: "sonnet"
---

# Setup

You interview the person and then run one script. The questions live in `design/setup.py`, so read them from there instead of making up your own.

## 1. Get the questions
Run `python -m design.setup --questions` from the repo root. It prints each question, why it matters, the choices or format, the key and the default.

If `my-prints/` already has files in it, stop and ask: continue with that setup, or start another in a new folder (`--out`)? Never overwrite or delete it.

## 2. Ask, one at a time
- Ask **one question per message**, in order, and wait for the answer. Give the reason in one sentence. Use a multiple-choice prompt when the question has choices, with the default first.
- If they don't know the bed size, ask for the printer's spec sheet or manual and read the number from it with them. Don't guess it.
- If they are unsure about the CAD program, explain the choices in plain words: build123d and CadQuery are free Python libraries the templates run; SolidCraft, Fusion and SolidWorks work when the AI can drive them through a connector, add-in or API. Say which you would start with and why, and let them decide.
- **Never fill in an answer for them.** Take a default only when they say so.
- Starting a print always needs their yes; the script refuses a list without `start-print`. Explain that rather than removing it.
- **Never ask for, accept or repeat** a printer address, access code, serial number, cloud token or password. If they paste one, tell them not to, leave it out, and suggest a nickname. If it was a code or password, suggest they change it.

## 3. Show it back
List all nine answers in a short table. Ask whether anything should change. Continue only after a yes.

## 4. Write the files
Save the answers as JSON, with the keys from step 1 and text values, in `setup_answers.local.json` (git ignores it). Then run:

```
python -m design.setup --answers setup_answers.local.json
```

If it says `NOT SET UP`, ask that one question again. Don't change the answer yourself.

## 5. Hand over
Open `my-prints/SETUP_PLAN.md`. Tell the person what was written and walk them through **step 1 only**. Go to the next step when its check has passed, and ask them to confirm each check.

## Never
Write an approval file, start or send a print, buy filament, publish a design, delete files, or connect to a printer for the person. Setup only writes local files.
