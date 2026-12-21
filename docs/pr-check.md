# Pull request check

Blueprint can review every pull request that touches a workflow specification.
The check:

- validates each changed specification and fails when one has errors (or
  warnings, with `strict`);
- marks which problems the pull request introduced and counts the ones it fixed;
- pins each problem to its line in the diff as a GitHub annotation;
- summarises the structural change (states, events, transitions and so on added,
  removed or changed);
- keeps one comment on the pull request up to date instead of adding a new one on
  every push. Pull requests that touch no specification get no comment.

## Set it up

Add `.github/workflows/blueprint.yml` to the repository that holds your
specifications:

```yaml
name: Blueprint

on:
  pull_request:

permissions:
  contents: read
  pull-requests: write # for the summary comment

jobs:
  review:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0
      - uses: KarouROk/Blueprint@v1.0.0
        with:
          paths: specs
```

To block merging on errors, make **Blueprint review** a required status check in
the branch protection rules.

### Inputs

| Input | Default | Meaning |
| --- | --- | --- |
| `paths` | every JSON specification | Files or folders to check, separated by spaces. Git pathspecs work, e.g. `:!specs/drafts`. |
| `base` | the pull request's base | Branch or commit to compare with. |
| `strict` | `false` | Fail on warnings as well as errors. |
| `comment` | `true` | Post or update the summary comment. |
| `token` | `github.token` | Token used to comment. |

The action sets the outputs `passed` (`true` or `false`) and `report` (the path
of the Markdown report), and always writes the report to the job summary.

Pull requests from forks get a read-only token, so the comment is skipped there;
annotations and the job summary still work.

## Run it locally

The same check runs from the command line, against your uncommitted changes too:

```bash
blueprint review --base origin/main
```

`--format markdown` prints the comment, `--format github` prints the
annotations, and `--out review.md` saves the Markdown alongside either. The
command exits with 1 when a changed specification fails, and with 2 when git
cannot compare with the base.

A file counts as a specification when it is a JSON object with `states` and
`initial_state`, so `package.json` and other JSON files are ignored.
