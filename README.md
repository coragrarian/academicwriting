# Academic Writing for Agrarian Sciences

[![Course: live](https://img.shields.io/badge/Course-live-2b6f50)](https://coragrarian.github.io/academicwriting/)
[![Publish Pages](https://github.com/coragrarian/academicwriting/actions/workflows/pages.yml/badge.svg?branch=main)](https://github.com/coragrarian/academicwriting/actions/workflows/pages.yml)
[![Code: MIT](https://img.shields.io/badge/Code-MIT-555555)](LICENSES/MIT.txt)
[![Content: CC BY-NC-SA 4.0](https://img.shields.io/badge/Content-CC_BY--NC--SA_4.0-555555)](LICENSES/CC-BY-NC-SA-4.0.txt)

An interactive self-study course for students and researchers who write
research articles in the Agrarian Sciences. It covers the Introduction,
Methods, Results and Discussion sections.

**Open the course:** <https://coragrarian.github.io/academicwriting/>

## What this repository is

This repository holds everything needed to make the course website: the
exercises, written as ordinary text files, and the software that turns those
files into web pages.

You never edit the web pages themselves. You edit the text files on the GitHub
website, and GitHub rebuilds and republishes the course by itself a few
minutes later.

## What do you want to do?

| I want to | Go to |
| --- | --- |
| Fix a typo, change an answer or add an exercise | [Editing guide](EDITING.md) |
| Add a person or a photo to the About page | [Editing guide: team list](EDITING.md#add-a-team-member-or-portrait) |
| Try a change and see what publishing would say before committing | [Editing guide: Authoring Studio](EDITING.md#try-a-change-before-committing-it-optional) |
| Find out why my change has not appeared on the website | [Editing guide: when publishing fails](EDITING.md#when-publishing-fails) |
| Look up the exact rule for some exercise formatting | [Authoring reference](AUTHORING.md) |
| Change how the website itself works (programmers) | [Development guide](DEVELOPMENT.md) |

## Before your first change

- **You do not need to install anything.** All editing happens on the GitHub
  website, in your browser.
- **The checks catch some formatting mistakes.** GitHub checks every
  change before publishing it. If the check finds a problem, the website keeps
  showing the previous version until the file is corrected.
- **The check cannot judge your teaching.** It cannot tell whether an answer is
  right or an explanation is clear, so look at your change on the course
  website once it is published.
- **You can recover an earlier version of a file.** GitHub keeps the versions
  saved in commits.
  Open any file and click **History** to see them.

## What is in this repository

| File or folder | What it is | Should you change it? |
| --- | --- | --- |
| `exercises/` | The course text, one file per module | Yes. This is where you work. |
| `people.yml` | The team list on the About page | Yes |
| `static/people/` | Photos for the team list | Yes, to add a photo |
| `templates/about.html` | The wording of the About page | Only the plain text between the tags, and carefully |
| `EDITING.md`, `AUTHORING.md` | The guides for editors | No |
| `course.manifest.json` | A record of the course structure, kept for programmers | No. A programmer updates it. |
| Everything else | Software, tests and other project files | No |

## If something goes wrong

1. Open the **Actions** tab, then the latest **Publish Pages** run. A red mark
   means your change was not published. The live course still shows the
   previous version.
2. Read the summary on that page. The
   [Editing guide](EDITING.md#when-publishing-fails) explains the most common
   messages and how to fix each one.
3. To undo a change, open the file and click **History**. Find the version from
   before your change, copy all of its text, paste it over the current text and
   commit it as a new change.
4. If you are stuck, contact the project coordinators listed on the course's
   About page. While the mark is red, learners still see the previous version,
   so there is no hurry.

## Project context

The resource was developed in connection with the project *Escrita acadêmica
em língua inglesa nas ciências agrárias: necessidades e insumos para
aplicações pedagógicas*, FAPEMIG **APQ-01173-22**.

**UFMG** is the executing institution; **FUNDEP** is the fund administrator.
We acknowledge support from **FAPEMIG** and **CAPES**.

## Licensing

- Original software is licensed under the [MIT License](LICENSES/MIT.txt).
- Original teaching material is licensed under
  [Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International
  (CC BY-NC-SA 4.0)](LICENSES/CC-BY-NC-SA-4.0.txt).

Quoted or adapted scholarly passages, institutional logos and marks,
trademarks, third-party images and other third-party assets retain their
original rights. See [LICENSE](LICENSE) for the licence scope and
[NOTICE.md](NOTICE.md) for third-party notices, including the bundled fonts.
