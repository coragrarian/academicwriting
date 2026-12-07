# Contributing

Thank you for helping with the course. What you need depends on what you are
changing.

## Changing the course content

Use the [Editing guide](EDITING.md). It shows, step by step, how to change
exercises and the team list on the GitHub website and how to check that your
change was published.

These habits keep the course in good order:

- **Make one change at a time.** A small change is easy to check and easy to
  undo.
- **Say what you changed.** When GitHub asks for a commit message, write one
  short sentence, such as "Fix a typo in Methods, Exercise 2".
- **Check the result.** After each change, open the **Actions** tab and wait
  for the green mark. Then look at the changed page on the course website.
- **Keep the `id:` lines.** They connect learners' saved answers to the right
  exercise. The [Editing guide](EDITING.md#protect-learners-saved-work)
  explains what each kind of change does to saved answers.
- **Keep quotations accurate.** Many exercises quote published research
  articles. Check any quotation and its reference against the source, and
  follow the terms in [NOTICE.md](NOTICE.md).

If anything is unclear, ask the project coordinators listed on the course's
About page before you change it.

## Changing the software

Read the [Development guide](DEVELOPMENT.md) first. Then:

1. Create a branch from `main` and make your change there.
2. Add or update tests for any behaviour you change.
3. Run the [developer checks](DEVELOPMENT.md#check-a-software-change) and make
   sure they all pass.
4. If the course-record check reports a difference,
   [update the course record](DEVELOPMENT.md#after-editors-have-changed-the-course)
   in the same pull request.
5. Open a pull request against `main`. Say what problem you solved, what you
   changed, which checks you ran and anything still unresolved.

Start each commit message with one of `feat:`, `fix:`, `docs:`, `test:`,
`style:`, `refactor:`, `ci:` or `chore:`, followed by a short lowercase
description with no full stop. For example:
`test: cover course navigation boundaries`.
