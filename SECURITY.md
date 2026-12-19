# Security

Blueprint is a local developer tool. `blueprint serve` binds to `127.0.0.1` by
default and has no authentication, so do not expose it to a network you do not
trust. The command warns you if you bind it to another address.

## What the code defends against

- **Guard and rule expressions are never executed.** They are parsed with
  Python's `ast` module and interpreted by a small whitelist: names, literals,
  `and`/`or`/`not`, comparisons and basic arithmetic on numbers. Calls,
  attribute access, subscripts and lambdas are rejected, and expressions are
  limited to 500 characters and 100 syntax nodes.
- **Specification files stay inside the workspace.** Ids must match
  `^[a-z][a-z0-9_]{0,63}$`, and resolved paths are checked to be inside the
  workspace folder, so `../` tricks cannot read or write other files.
- **Writes are atomic.** Files are written to a temporary file and renamed, so
  a crash never leaves half a specification on disk.
- **Inputs are bounded.** Request bodies over 1 MB are refused, specification
  files over 1 MB are not read, and specifications are capped at 200 states and
  1,000 transitions. Simulations run at most 1,000 steps.
- **Browser hardening.** The editor is served with a strict Content Security
  Policy: everything must come from the server itself, fonts are bundled
  locally, and the only inline scripts allowed are the ones in the build,
  pinned by their SHA-256 hashes. Responses also carry `X-Frame-Options: DENY`,
  `X-Content-Type-Options: nosniff` and `Referrer-Policy: no-referrer`, and CORS
  only allows the local development server.
- **Secrets stay secret.** The language model API key is read from the
  environment as a `SecretStr`, is never logged and is never returned by the
  API. `.env` is ignored by Git.
- **Agents cannot save broken specifications.** The MCP `save_spec` tool
  refuses any specification that has validation errors.

## Reporting a problem

Please open a private security advisory on GitHub rather than a public issue.
