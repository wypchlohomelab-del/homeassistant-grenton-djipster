# Grenton Home Assistant Integration

Custom HA integration for the Grenton smart home system. It talks to the CLUs over their own
encrypted UDP protocol and reads `om.lua` over TFTP.

## Project Structure

- `custom_components/homeassistant_grenton/`: integration source (domain `grenton`; installed on
  HA as `custom_components/grenton/`, since HA uses the domain, not the folder name)
- `deploy.sh`: deploys to the **test** HA, for Claude (Git Bash)
- `deploy.ps1`: the owner's manual deploy to the **production** HA
- `docs/BACKLOG.md`: where the backlog lives (an issue tracker outside this repo). Do not add
  backlog files to this repo.

## Environments

Development and testing happen on a **test** HA, against a test Grenton installation. **Never
deploy to, restart or test against the production HA.** A version moves to production only when
the owner says so.

This installation's hosts, VM, SSH access and log command are in `CLAUDE.local.md` (gitignored,
loaded with this file), and the values `deploy.sh` uses are in `.env` (see `.env.example`).

@CLAUDE.local.md

## Deploy Workflow (for Claude)

After any code change, deploy to the test HA and check the logs:

1. `bash deploy.sh` copies the integration to the test HA, restarts HA Core and waits for it.
2. Check the HA Core log for `grenton` errors (command in `CLAUDE.local.md`).
3. If there are errors, fix them and repeat. Report what changed and whether the log is clean.

Never claim a fix works without deploying it to the test HA and checking its log.

## Notes

- Empty string values from the Grenton coordinator must be treated as `None` (not passed to `int()`)
- This repository is public on GitHub: no project keys, tokens, `.omp`
  files, `.env`, `CLAUDE.local.md`, host addresses or real object names in commits.

## Tests

Offline tests cover the pure modules (no Home Assistant installed); mapper and entity tests need
HA and don't exist yet. Use Python 3.14, the version ha-dev's Core runs:

```bash
py -3.14 -m venv .venv && .venv/Scripts/python.exe -m pip install pytest "pydantic>=2.12.2" cryptography
.venv/Scripts/python.exe -m pytest -q tests
```

To run against real projects too, generate their CLU files in the smarthome repo
(`tools/grenton/grenton.py generate HEAD:GrentonProject/dev/test.omp --out <dir>`) and point
`GRENTON_OMLUA_DIR` at `<dir>` (several dirs separated by `;` on Windows). Never copy real
`OM.LUA` files into this repo. Known gaps are strict xfails tagged with their smarthome story.
