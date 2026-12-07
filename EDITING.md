# Edit the course

## What you can change

| What | Where |
| --- | --- |
| Exercises and module text | `exercises/<module>.md`. Each file contains one module. |
| The team list on About | [people.yml](people.yml) |
| Portraits | `static/people/` |
| About page wording | [templates/about.html](templates/about.html). This file uses HTML, the text and tags that describe a web page. Change only the wording between tags. |

Ask a developer about changes elsewhere. Every `.md` file inside `exercises/` becomes a module, so keep notes and drafts outside that folder. The software displays the purposes in the first Introduction exercise in the fixed order D, B, A, C.

## Make a change on GitHub

A **commit** saves a change with a short message. The **`main` branch** is the repository's primary copy and supplies the live course.

1. Open the file on GitHub. Make sure you are viewing the `main` branch.
2. Click the pencil button above the file to open the editor.
3. Make your changes and check the **Preview** tab. It shows the Markdown layout. The course website adds the interactive controls.
4. Click **Commit changes...**. In **Commit message**, say what you changed. Select the option to commit directly to `main` and click **Commit changes**.

You need write access to commit directly. If GitHub offers **Fork this repository**, ask a maintainer to arrange access. A fork is a separate copy under your account.

## How a module file is organised

**Front matter** is the block between the two `---` lines at the top of a module file.

| Field | What you enter |
| --- | --- |
| `id` | A unique name for the module's address. Use lowercase letters and digits, with single hyphens between words. Keep an existing value. |
| `title` | The displayed module name. Use the same text in the module heading. |
| `order` | A whole number for where the module appears. Lower numbers go first. If two modules share a number, their `id` values decide the order. The default is zero. |
| `summary` | A short optional description for the course home page. |

A **heading** is a title on its own line. The number of `#` signs gives its level.

| Heading | What it starts |
| --- | --- |
| `#` | The module. Use it once. |
| `##` | A subsection. A module needs at least one. |
| `###` | An exercise within a subsection. |
| `####` | An `Item` with its own questions, or a worked `Model`. |

Put a separate `<!-- agrarian` comment with an `id:` line directly beneath each subsection or exercise heading. Blank lines may separate the heading and comment. The comment keeps learners' saved answers attached to the right exercise when headings change. Give each exercise a different ID within its subsection, and each subsection a different ID within its module.

Start a paragraph with `**Instructions:**` to show it as instructions. Here is a complete module with front matter, headings and their comments.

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

Put these examples inside an exercise, below its `id:` comment. Each `[x]` marks a correct answer.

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

The learner sees a drop-down list inside a sentence. Use two alternatives separated by `|`. Put any longer wording inside the marked alternative. The other alternative can be one word, or `was`, `were`, `has`, `have` or `had` followed by one word.

```markdown agrarian exercise valid
> Soil moisture <mark class="correct-answer">was measured daily</mark> | declined.
```

### Gaps with an answer bank

The learner chooses from the answer bank at each blank. Give every blank a different label. Mark each correct entry with its label. Leave extra choices unlabelled.

```markdown agrarian exercise valid
**Instructions:** Pick a word for each gap.

> The trial __________ [A] whether the treatment __________ [B] yield.

**Answer bank:**

- <mark class="correct-answer">[A]</mark> tested
- <mark class="correct-answer">[B]</mark> increased
- described
```

### Typed gaps

The learner types into the blank. The course ignores extra spaces and differences in capitalisation. Give every answer a marked label.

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

The learner sees a table and chooses a label for each purpose. Give every table row its own label and one matching purpose. Write `\|` for a literal vertical bar inside a table cell.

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

The learner sees the shared message after checking, and the message for the selected option. Put shared feedback before the first `#### Item`. For an Item's own feedback, put the comment directly under its heading, before the question.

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

The learner sees the worked answer before answering their own question. The model is outside the score.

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

### Fix a typo

1. Find the text and correct it in place.
2. Check the surrounding paragraph or answer in **Preview**.

A typo fix in ordinary prose keeps saved answers. A typo fix in an answer choice clears the exercise's saved answers on the learner's next visit.

### Change the correct answer

1. In a choice list, move `[x]` to the correct option. For a labelled gap or matching question, update the mapping label while keeping the option text and order.
2. Check that the answer markers and any feedback agree with the new answer.

Saved drafts stay when you change only the answer key, and checked answers are scored again. Changing from single choice to multi-select or back clears saved answers.

### Reword instructions or feedback

1. Edit the wording after `**Instructions:**`, or the message text inside the feedback comment.
2. Keep the feedback labels, spacing before each line and comment boundaries intact.

Saved answers stay.

### Add an exercise at the end of a subsection

1. At the end of the subsection, add the next `### Exercise N` heading and its own `id:` comment. Start a subsection's numbering at 1.
2. Paste a response template and adapt its instructions, options and feedback.

Saved answers for existing exercises stay.

### Insert an exercise in the middle

1. Renumber the later `Exercise N` headings in that subsection. Keep their existing `id:` lines.
2. Add the new numbered heading and give it a new descriptive ID such as `identify-the-procedure`. Paste and adapt a response template.

Saved answers stay with the original exercises when their IDs stay with them.

### Add a subsection

1. Add a `##` heading to the module and put a new `id:` comment directly below it.
2. Add introduction text and any exercises. Start at `Exercise 1` if you use numbered headings.

Saved answers in existing subsections stay.

### Add a module

1. Create a `.md` file in `exercises/` using the complete module example. Choose a new module ID, a title and its place in the sequence.
2. Give it a matching `#` heading and at least one `##` subsection. Give each new subsection and exercise its own ID.

Saved answers in the existing modules stay.

### Remove an exercise

1. Delete the exercise heading and everything in its block, up to the next exercise or subsection heading, or the end of the file.
2. Renumber later `Exercise N` headings in the subsection. Keep their `id:` lines.

The deleted exercise's saved answers remain in the learner's browser and are ignored by the course.

### Add a team member or portrait

1. Open `people.yml`. Replace a complete `- placeholder: true` entry with a `- name: Public Name` entry. Follow an existing entry for the spacing of optional `role` and `affiliation` lines.
2. For a portrait, upload the image to `static/people/`. Then add `portrait: people/filename.jpg` under the person's name. A profile address in `profile_url` must begin with `https://`.

Team changes keep all saved answers.

## Protect learners' saved work

1. Never edit or delete the `id:` line of a heading you keep.
2. Give a new exercise or subsection its own ID.
3. Changing the text of any option, answer-bank entry, inline alternative or matching purpose clears learners' saved answers for that exercise on their next visit. This includes typo fixes.

| This change | Saved answers |
| --- | --- |
| Reword prose, instructions, feedback, a worked model or a heading that keeps its ID | Stay. |
| Change which answer is correct while keeping the choices and response type, or change a typed answer in the key | Stay. Checked answers are scored again when the learner visits. |
| Change option text or add, remove or reorder questions, Items or choices | Clear for that exercise on the next visit. The home page updates its completed count after the exercise is visited. |
| Change the module title or order, or reorder exercises in the same subsection while keeping IDs | Stay. |
| Move an exercise to a different subsection, change an ID or remove an exercise | The course ignores answers saved under the old address. |

## Publishing

A **workflow** is a set of automatic steps on GitHub. **Actions** is the repository tab that shows workflows and their results. Each commit to `main` starts **Publish Pages** automatically.

1. Open **Actions**, select **Publish Pages** and open the run for your commit.
2. A green result means the changed site was published. A red result means the live site has not changed.
3. Open the run's **Summary** to see what happened. Allow a few minutes for publishing.
4. To run publishing again after a temporary failure, select **Publish Pages** in **Actions**, click **Run workflow**, select `main` and click **Run workflow** again.

### When publishing fails

Read the summary for the file and the affected heading or exercise. Fix the file and commit the correction.

| Message (as shown) | What it means | How to fix it |
| --- | --- | --- |
| `publication requires front matter with id and title` | The opening block is missing. | Copy the front matter from the complete module example and fill in its fields. |
| `level-one title … must equal front matter title …` | The module name appears in two different forms. | Make the `#` heading text match the `title` at the top. |
| `publication requires an explicit subsection id` | A subsection is missing its ID comment. | Add the comment directly under the `##` heading. |
| `publication requires an explicit exercise id` | An exercise is missing its ID comment. | Add the comment directly under the `###` heading. |
| `exercise number must equal its position …` | The number in the title disagrees with the exercise's position in the subsection. | Renumber the headings from 1 and keep the ID comments with their exercises. |
| `duplicate exercise id … within subsection` | Two exercises share an ID. | Give the new exercise another ID and keep the older exercise's ID. |
| `choice list has no correct answer` | All options are unchecked. | Mark the correct option or options with `[x]`. |
| `gap […] has no canonical answer` | A blank has no marked answer for its label. | Add a corresponding marked label to the answer bank or key. |
| `feedback references unknown option …` | The feedback names a letter that is absent from the choices. | Match the feedback letters to the letters in the choice list. |
| `malformed YAML: …` | The course check could not read the settings or a comment. | Check the indicated line for repeated fields, missing punctuation and spacing. Compare it with a template. |

Ask a developer if the table does not explain the red result, or if the failure is in **Check every page and exercise** or **Check every exercise in a browser**.

## Previewing on your own computer (optional)

1. Install uv, the tool that runs the course builder. Use the appropriate command below. [Official uv installation instructions](https://docs.astral.sh/uv/getting-started/installation/#standalone-installer)

   On Windows, use PowerShell.

   ```sh
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```

   On macOS or Linux, use this command.

   ```sh
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

2. In the repository, open **Code** and choose **Download ZIP**. Unpack the file. You can also use GitHub Desktop to get the files.
3. Open a terminal, where you can type commands, in the folder that contains `people.yml`. Run:

   ```sh
   uv run --frozen --no-dev agrarian preview
   ```

   The first run downloads the libraries and, if needed, Python. The preview opens in your browser. Press Ctrl+C in the terminal to stop it.

Editing and previewing on your computer does not publish anything.

## Further reference

[AUTHORING.md](AUTHORING.md) lists every authoring rule and every error message.
