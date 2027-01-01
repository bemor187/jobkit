# jobkit

Scripts and skill instructions for a Grok Bot job-application assistant: scan LinkedIn, company career boards and Indeed/LinkedIn job-alert emails, score each job against your own rules, log every decision once, and build truthful tailored resume and cover letter PDFs.

Contains no personal data. Each user fills in their own profile during setup.

## Install
```bash
curl -fsSL https://raw.githubusercontent.com/bemor187/jobkit/main/install.sh | bash -s -- /workspace/job-search
```
Rerunning it updates the tools and never overwrites your data. `bash install.sh --version` prints the version, and the installer writes it to `<root>/tools/VERSION`.

## Test
```bash
python3 scripts/check.py
```

`scripts/check.py` byte-compiles every `.py` under `skills/`, syntax-checks `install.sh` and every `.sh` under `skills/` with `bash -n` (when bash is installed), parses every `.json` under `skills/`, and runs `skills/jobkit-setup/scripts/test_package.py`. To run only the package test:

```bash
python3 skills/jobkit-setup/scripts/test_package.py
```

Requires Python 3.9+ (standard library only).

## Rules the tools enforce
- Never invent experience, dates, titles or credentials; a never-claim list blocks terms you don't have.
- The application log is append-only, and a job is never applied to twice.
- Nothing is scanned or submitted until setup is complete and confirmed.
