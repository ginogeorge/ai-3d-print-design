# print-design plugin for Claude Code

Two skills:

| Skill | What it does |
|---|---|
| `/print-design:setup` | Asks the setup questions one at a time, then runs `python -m design.setup` to write `my-prints/` and your plan |
| `/print-design:design` | Takes a sentence and walks the nine steps, stopping for your OK on the drawings and your yes before any print |

Start it from the repo folder:

```
claude --plugin-dir agents/print-design
```

The skills run the scripts in `design/`; the gates live in those scripts, not in the skill text, so a skill that skips a step still can't get a part past them.
