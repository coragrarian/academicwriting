# Edit the course

## Words you will see

| Word | Meaning |
| --- | --- |
| Repository | The project on GitHub that holds the files for the course. |
| File and folder | A file holds content such as text or a photo. A folder groups files and other folders. |
| Markdown | The text format of the exercise files. Signs such as `#` give the text its layout. |
| Heading | A title on its own line. The number of `#` signs gives its level. |
| Commit | A saved change with a short message about what you changed. |
| `main` | The primary copy of the repository, also called the main branch. It supplies the live course. |
| Actions | The GitHub tab that shows workflows (sets of automatic steps) and their results. |
| ID | A name in an `id:` line that keeps a module, subsection or exercise tied to its address. |

## What you can change

| What | Where |
| --- | --- |
| Exercises and module text | `exercises/<module>.md`. Each file contains one module. |
| The team list on About | [people.yml](people.yml) |
| Portraits | `static/people/` |
| About page wording | [templates/about.html](templates/about.html). It uses HTML (text and tags that describe a web page). Change only the wording between the tags. |

Ask a developer about changes elsewhere. Every `.md` file in `exercises/` becomes a module. Keep notes and drafts outside that folder. The software shows the purposes in the first Introduction exercise in the order D, B, A, C.

## Make a change on GitHub

You need write access to save a change directly to `main`. If GitHub offers **Fork this repository** (make a separate copy under your account), ask a maintainer to arrange access.

1. On the repository's **Code** tab, select `main` in the menu above the list of files.
2. Open the file you want to change.
3. Click the pencil above the file to open the editor.
4. Make your change in the text box.
5. Click **Preview** to check the Markdown layout. The course website adds the controls learners use.
6. Click **Commit changes...**.
7. Write a short description in **Commit message**.
8. Select the option to commit directly to `main`.
9. Click **Commit changes**.

## How a module file is organised

The settings block at the top of the file is between the two `---` lines.

| Line | What you enter |
| --- | --- |
| `id` | A unique name for the module's address. Use lowercase letters and digits, with single hyphens between words. Keep an existing ID. |
| `title` | The name learners see. Use the same text in the module heading. |
| `order` | A whole number. Lower numbers go first. If two modules share a number, their IDs decide the order. If you leave out the line, the number is zero. |
| `summary` | A short description for the course home page. You can leave it out. |

| Heading | What it starts |
| --- | --- |
| `#` | The module. Use this heading once. |
| `##` | A subsection. Every module needs at least one. |
| `###` | An exercise within a subsection. |
| `#### Item` | A part of an exercise with questions for the learner to answer. |
| `#### Model` | A worked example the learner can read before answering. |

Put a separate `<!-- agrarian` comment (a note the course reads) with an `id:` line directly below each subsection or exercise heading.
You can leave blank lines between the heading and the comment. Keep this ID to attach learners' saved answers to the same exercise when the heading changes. Give each subsection a different ID within its module. Give each exercise a different ID within its subsection. Start a paragraph with `**Instructions:**` to show it as instructions. The complete example shows the settings, headings, ID comments and instructions.

```markdown agrarian module valid
---
id: abstract
title: The Abstract
order: 5
summary: A short account of the whole study.
---

# The Abstract

## Purpose of the Abstract

<!-- agrarian
id: purpose-of-the-abstract
-->

An abstract summarises the whole study.

### Exercise 1

<!-- agrarian
id: identify-the-abstract
-->

**Instructions:** Choose the best description of an abstract.

- [x] A short summary of the study
- [ ] A list of the references
```

## Templates to copy

Put a template below the exercise's ID comment. Each `[x]` marks a correct answer.

### Single choice

The learner sees one button per option and chooses one answer.

```markdown agrarian exercise valid
**Instructions:** Choose the section that explains how the study was conducted.

- [x] a) Methods
- [ ] b) Discussion
```

### Multi-select

The learner sees tick boxes and selects every correct answer.

```markdown agrarian exercise valid
**Instructions:** Select the details commonly found in a Methods section.

- [x] Sampling period
- [ ] Implications for future policy
- [x] Measurement procedures
```

### Inline choice

The learner sees a drop-down list in a sentence. Separate two alternatives with `|`. Put any longer wording inside the part marked as correct. The other alternative can be one word, or `was`, `were`, `has`, `have` or `had` followed by one word.

```markdown agrarian exercise valid
> Soil moisture <mark class="correct-answer">was measured daily</mark> | declined.
```

### Gaps with an answer bank

The learner chooses from the answer bank at each blank. Give every blank a different letter or number. Highlight that same letter or number next to the correct entry. Leave extra choices unlabelled.

```markdown agrarian exercise valid
**Instructions:** Pick a word for each gap.

> The trial __________ [A] whether the treatment __________ [B] yield.

**Answer bank:**

- <mark class="correct-answer">[A]</mark> tested
- <mark class="correct-answer">[B]</mark> increased
- described
```

### Typed gaps

The learner types into the blank. The course ignores extra spaces and differences in capitalisation. Give every answer a highlighted letter or number.

```markdown agrarian exercise valid
<!-- agrarian
interaction: typed-gap
-->

**Instructions:** Type the missing verb form.

> The sample __________ [1] at 4 °C.

**Answer key:**

- <mark class="correct-answer">[1]</mark> was stored
```

### Matching

The learner sees a table and chooses a label for each purpose. Give every row its own label and one matching purpose. Write `\|` to put a vertical bar inside a table cell.

```markdown agrarian exercise valid
**Instructions:** Match each purpose to a sentence.

| Label | Sentence |
| --- | --- |
| A | Samples were dried for 24 hours. |
| B | Grain yield increased by 14%. |

**Purposes:**

- <mark class="correct-answer">B</mark> Report a finding.
- <mark class="correct-answer">A</mark> Describe a procedure.
```

### Feedback

After checking an answer, the learner sees the shared message and the message for the selected option. Put shared feedback before the first `#### Item`. Put an Item's own feedback comment directly below its heading, before its question.

```markdown agrarian exercise valid
<!-- agrarian
feedback:
  correct: This sentence describes a procedure.
  incorrect: Look for a sentence that says how the measurements were made.
  options:
    a: This explains how the team measured the seeds.
    b: This sentence reports an outcome.
-->

**Instructions:** Choose the sentence that belongs in Methods.

- [x] a) We weighed each sample.
- [ ] b) Seed mass increased.
```

### Worked model

The learner sees the worked answer before answering their own question. The course leaves the worked example out of the score.

```markdown agrarian exercise valid
**Instructions:** Use the model to distinguish a procedure from a finding.

#### Model

- [x] Procedure: We weighed the roots.
- [ ] Finding: Root mass increased.

#### Item A

Which sentence describes a procedure?

- [x] We dried the shoots for 24 hours.
- [ ] Shoot mass increased.
```

## Common edits

For an existing file, start in GitHub's editor. Commit your change when you finish a recipe.

### Fix a typo

1. Correct the typo in the text box.
2. Check the surrounding paragraph or answer in **Preview**.

A prose typo fix keeps saved answers, and a fix in an answer choice clears the exercise's saved answers on the learner's next visit.

### Change the correct answer

1. For a choice list, move `[x]` to the correct option. For a labelled gap or matching question, change the letter or number inside the highlighted answer. Keep the option text and order.
2. Check the answer markers against the answers you want to accept.
3. Check the feedback against the same answers.

Switching between single choice and multi-select clears saved answers. If you change only the answer key, saved drafts stay and the course scores checked answers again on the next visit.

### Reword instructions or feedback

1. Edit the wording after `**Instructions:**` or inside the feedback comment, keeping the feedback labels, spaces at the start of each line and the comment's opening and closing lines.

Saved answers stay.

### Add an exercise at the end of a subsection

1. Type the next `### Exercise N` heading at the end of the subsection, starting at `Exercise 1` if it is the first.
2. Add a new ID comment below the heading.
3. Paste a template for the kind of question you want.
4. Adapt its instructions, options and feedback for your exercise.

Saved answers for existing exercises stay.

### Insert an exercise in the middle

1. Renumber the later `Exercise N` headings in that subsection, keeping their existing `id:` lines.
2. Type the new numbered heading in the space you made.
3. Add an ID comment with a new descriptive ID such as `identify-the-procedure`.
4. Paste a template for the kind of question you want.
5. Adapt the template for your exercise.

Saved answers stay with the original exercises when their IDs stay with them.

### Add a subsection

1. Add a `##` heading to the module.
2. Add a new ID comment directly below it.
3. Type your introduction below the comment.
4. Add any exercises, starting at `Exercise 1` if you use numbered headings.

Saved answers in existing subsections stay.

### Add a module

1. Open the `exercises/` folder on `main`.
2. Open **Add file**.
3. Choose **Create new file**.
4. Enter a filename ending in `.md`.
5. Paste the complete module example.
6. Fill in a new module ID, the title and the number for its place in the course.
7. Make the `#` heading match the title at the top.
8. Write your first `##` subsection using the example as a guide.
9. Give each new subsection and exercise its own ID.

Saved answers in the existing modules stay.

### Remove an exercise

1. Select the exercise heading and everything below it up to the next exercise heading, the next subsection heading or the end of the file.
2. Delete the selected text.
3. Renumber the later `Exercise N` headings in the subsection, keeping their `id:` lines.

The deleted exercise's answers stay in the learner's browser and the course ignores them.

### Add a team member or portrait

1. For a portrait, open the `static/people/` folder on `main`.
2. Open **Add file**.
3. Choose **Upload files**.
4. Select the image using **choose your files**.
5. Commit the upload directly to `main`.
6. Open `people.yml` for editing. Start here if you are adding a name only.
7. To add a name, replace a whole anonymous entry (`- placeholder: true`) with `- name: Public Name`, using the person's public name.
8. To add a role or affiliation, copy the spacing of the optional `role` or `affiliation` lines from an existing entry.
9. For a portrait, add `portrait: people/filename.jpg` under the person's name, using the uploaded file's name.
10. If you add a profile address in `profile_url`, use one that begins with `https://`.

Team changes keep all saved answers.

## Protect learners' saved work

1. Keep the `id:` line of each heading you keep.
2. Give each new exercise or subsection its own ID.
3. Before editing the text of an option, answer-bank entry, inline alternative or matching purpose, check the effect below. Even a typo fix in that text clears answers for the exercise on the next visit.

| This change | Saved answers |
| --- | --- |
| Reword prose, instructions, feedback, a worked model or a heading that keeps its ID | The answers stay. |
| Change which answer is correct while keeping the choices and kind of question, or change the answer in a typed key | The answers stay. The course scores checked answers again on the next visit. |
| Change option text, or add, remove or reorder questions, Items or choices | The answers for that exercise clear on the next visit. The home page then updates its count of completed exercises. |
| Change a module title or order, or reorder exercises in the same subsection while keeping IDs | The answers stay. |
| Move an exercise to a different subsection, change an ID or remove an exercise | The course ignores answers saved under the old address. |

## Publishing

Each commit to `main` starts **Publish Pages**. Allow a few minutes for it to finish. A green mark means your change is live. A red mark means learners still see the previous version.

1. Open **Actions**.
2. Select **Publish Pages**.
3. Open the run with your commit message.
4. Read **Summary** to see what happened.
5. Once the mark is green, open the changed page on the [course website](https://coragrarian.github.io/academicwriting/) to read it as a learner would.

### Run publishing again after a temporary failure

1. Open **Actions**.
2. Select **Publish Pages**.
3. Click **Run workflow**.
4. Select `main` in the **Branch** menu.
5. Click **Run workflow** again.

### When publishing fails

1. Read **Summary** for the affected file and heading or exercise. A location like `research_team[1]` means the first entry in `research_team`.
2. Correct the entry or section using the table below.
3. Commit the correction.

| Message (as shown) | What it means | How to fix it |
| --- | --- | --- |
| `publication requires front matter with id and title` | The opening settings block is missing. | Copy it from the complete module example and fill in its lines. |
| `level-one title … must equal front matter title …` | The same module has two names. | Make the `#` heading match the `title` at the top. |
| `publication requires an explicit subsection id` | A subsection is missing its ID comment. | Add the comment directly under the `##` heading. |
| `publication requires an explicit exercise id` | An exercise is missing its ID comment. | Add the comment directly under the `###` heading. |
| `exercise number must equal its position …` | The heading has the wrong exercise number. | Renumber the headings from 1 and keep each ID comment with its exercise. |
| `duplicate exercise id … within subsection` | Two exercises share an ID. | Give the new exercise a different ID and keep the older exercise's ID. |
| `choice list has no correct answer` | All options are unchecked. | Mark the correct option or options with `[x]`. |
| `gap […] has no canonical answer` | No marked answer matches the letter or number of a blank. | Add the matching highlighted letter or number to an answer in the bank or key. |
| `feedback references unknown option …` | The feedback names a letter missing from the choices. | Match the feedback letters to the letters in the choice list. |
| `malformed YAML: …` | The course check could not read the settings or a comment. | Check the indicated line for repeated fields, missing punctuation and spacing. Compare it with a template. |
| `a placeholder must contain only placeholder: true` | An anonymous entry also has a name or other lines. | Replace the whole entry with a named one or keep only `- placeholder: true`. |
| `a named entry requires name` | A public entry is missing a name. | Add the person's public name in `name`. |
| `unknown field …` | An entry uses a field name the course does not recognise. | Compare it with an existing entry and correct or remove the field. |
| `portrait … must be a file inside static/` | The course cannot use the portrait at that address. | Put the photo in `static/people/` and use its exact name after `portrait: people/`. |
| `profile_url must start with https://` | The profile address has the wrong beginning. | Use an address that begins with `https://` or remove the `profile_url` line. |

You can fix a red result in **Check the course files** using this table. Ask a developer if the table does not explain the message, or if a later step fails, such as **Check every page and exercise** or **Check every exercise in a browser**.

## Try a change before committing it (optional)

The Authoring Studio is a page where you can try a change and see what publishing would say before you commit. You never need it: everything above works without it. Nothing you do in the Studio is saved or published.

1. Open the [Authoring Studio](https://coragrarian.github.io/academicwriting/studio/). The first visit takes a few seconds while it loads.
2. Choose the file in **File**. The Studio starts from the published course.
3. Make your change in **Source**, on the left. A moment later, the band at the top turns green or red. It uses the same checks as publishing.
4. If the band is red, read the problem under it. It says what the message means and how to fix it. Click **Show me where** to go to the part with the problem.
5. Read your change on the right, as learners will see it. Click anything there to find its line in the source. Moving the cursor in the source moves the page.
6. Read the yellow panel if it appears. It names the exercises whose saved answers your change would clear or leave behind.
7. When the band is green, click **Copy this file** and then **Open this file on GitHub**. In GitHub's editor, select all the text, paste your copy over it and commit as in [Make a change on GitHub](#make-a-change-on-github).

The Studio shades every `id:` line from the published course and does not let you change it, because learners' saved answers depend on it. You can still delete a whole exercise.

If your last commit did not publish, the Studio still starts from the version before it. Open the file on GitHub, copy all of its text and paste it over the text in **Source** to find the problem.

## Previewing on your own computer (optional)

You never need this to edit or publish on GitHub. Edits and previews on your computer stay on your computer.

1. Install uv (the tool that runs the course builder) with the command for your computer. [Official uv installation instructions](https://docs.astral.sh/uv/getting-started/installation/#standalone-installer)

   On Windows, run this in PowerShell.

   ```sh
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```

   On macOS or Linux, run this in a terminal (a window for typing commands).

   ```sh
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

2. Open **Code** on the main page of the repository.
3. Choose **Download ZIP**. You can also use GitHub Desktop to get the files.
4. Unpack the downloaded ZIP file to a folder.
5. Open a terminal in the folder that contains `people.yml`.
6. Run this command.

   ```sh
   uv run --frozen --no-dev agrarian preview
   ```

   The first run downloads the libraries and, if needed, Python. The preview opens in your browser.

7. Press Ctrl+C in the terminal when you want to stop the preview.

## Further reference

[AUTHORING.md](AUTHORING.md) lists every authoring rule and every error message.
