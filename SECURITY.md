# Security policy

## Reporting a vulnerability

Please do not open a public issue. Report it privately through
[GitHub security advisories](https://github.com/KarouROk/Blueprint/security/advisories/new)
with the steps to reproduce it and the version or commit you tested. We will
acknowledge the report, keep you informed while we fix it, and credit you in the
advisory if you wish.

## Supported versions

Security fixes go into the latest release and the `main` branch.

## Running Blueprint yourself

Locally, `blueprint serve` binds to `127.0.0.1` and has no sign-in, so do not
expose it to a network you do not trust; the command warns you if you bind it to
another address. The hosted mode, which requires every request to carry a
verified access token, is the one to use for a team.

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
  only allows configured origins.
- **Secrets stay secret.** The language model API key is read from the
  environment as a `SecretStr`, is never logged and is never returned by the
  API. `.env` is ignored by Git.
- **Hosted mode checks identity on every request.** Access tokens are verified
  against the identity provider's public keys (audience, issuer and expiry), and
  every query is scoped to an organisation the user belongs to. Database tables
  are closed to the public data API; only the server reads them.
- **Invitations are single-use.** Each link is a random token that only works for
  the email address it was sent to.
- **Payment events are verified.** Billing webhooks are accepted only with a
  valid, recent signature.
- **Agents cannot save broken specifications.** The MCP `save_spec` tool
  refuses any specification that has validation errors.
