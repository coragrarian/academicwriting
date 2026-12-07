# Contributing

To update course content or public team information, start with [EDITING.md](EDITING.md). To change the software, use [DEVELOPMENT.md](DEVELOPMENT.md) for the architecture and verification commands.

## Software changes

Create a branch from `main`.

```sh
git switch main
git switch -c your-change
```

Keep each change focused. Put the change in the layer that owns the behaviour and include regression coverage when behaviour changes. For Markdown grammar and the effect of changes on saved answers, see [AUTHORING.md](AUTHORING.md#7-identity-and-learner-data). Check quotations and scholarly attribution against their sources and follow the licensing scope in [NOTICE.md](NOTICE.md).

Use a Conventional Commit prefix from `feat:`, `fix:`, `docs:`, `test:`, `style:`, `refactor:`, `ci:` or `chore:`. Write a lowercase imperative subject after the prefix, with no trailing full stop. An example is `test: cover course navigation boundaries`.

Run the [developer gate](DEVELOPMENT.md#build-and-verification) before submitting. If editors have changed course structure or answers, [review and refresh the manifest](DEVELOPMENT.md#after-editors-have-changed-content).

Push your branch when authorised and open a pull request against `main`. Explain the problem, the change, the checks you ran and any unresolved limitation. For presentation changes, inspect representative desktop and mobile pages.
