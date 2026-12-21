# Security

This repository is a template. It contains no credentials, printer addresses, access codes, hostnames or real customer data. The sample part and every object size in it are invented.

- Keep printer access codes, cloud tokens and API keys in your printer tool's own settings or a secrets manager, never in this repo or in `my-prints/config.json`. Setup never asks for them.
- Nothing here talks to a printer. `design.print_gate` only checks that an approval names the exact file before you send it with your own tool.
- `tools/privacy_scan.py` runs in CI and fails on IPs, e-mail addresses, tokens, card-like numbers and account tails; pass `--denylist` with a private list of your own names to check those too.
- If you find something sensitive committed here, please open an issue without quoting the value, or contact the author through [ginojohn.com](https://ginojohn.com/contact).
