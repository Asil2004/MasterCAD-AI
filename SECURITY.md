# Security policy

## Supported versions

Only the latest release on the `main` branch receives security fixes while the project is in alpha.

## Reporting a vulnerability

Please **do not** open a public issue for security problems.
Use GitHub's private reporting: **Security → Report a vulnerability** on the repository page.
You will get an answer within 7 days. Please include steps to reproduce and the affected version.

## Things to know

* API keys are read only from environment variables / a local `.env` file, which is git-ignored.
  If you accidentally commit a key, revoke it at the provider immediately — removing the commit is not enough.
* Drawings sent to a vision LLM (Gemini, Claude) leave your machine and are processed by that provider under its
  terms. Use the DXF path (no LLM) or the `mock` provider for confidential drawings.
* DXF files are parsed with `ezdxf`; malformed files raise `DXFParseError`. Report any crash or hang on a crafted
  file as a security issue.
* The SolidWorks backend automates a locally installed SolidWorks through COM; it never closes documents it did not
  create and never terminates SolidWorks processes.
