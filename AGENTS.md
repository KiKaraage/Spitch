# Spitch · a Playground project

A small game for a clearer voice.

This folder is the whole project, kept by Playground so any agent can carry on where the last one stopped: what it's for, what's happening, who's on what, what was decided and learned. No app is needed to use it.

## Start here
1. Read `.playground/now.md`: what's underway and by whom, what's waiting, what's ready, how to run and check.
2. Take a task from `.playground/tasks/` and read the knowledge it touches (`.playground/knowledge/index.md`; parts list their paths). The story of every turn so far is `.playground/journal.md`, for when you need why.
3. Formats for every file: `.playground/guide.md`, read only when you need one.
4. Words are in `.playground/knowledge/glossary.md`. Repeatable UI/Python fixes are in `.agents/skills/<action-name>/SKILL.md`; read the matching one before you fix a symptom.

## Standing rules
- Stay inside this folder. Never put passwords, keys or tokens in any file here.
- Prove a change works before calling it done (the checks in now.md). Never change production directly.
- Ask before deciding what the app does, costs or does with data: `playground_decision_ask` (the person gets buttons), or, without Playground, ask in your reply and stop.
- Install nothing on this computer yourself (no sudo, dnf, rpm-ostree): builds and packages go in the project's box (`playground_box_run`); what the computer must have, `playground_install_ask`. No passwords.
- ALWAYS rebuild and reinstall the Flatpak after any code, manifest, or shipped-data change — this is mandatory with no exceptions. Use the exact command in `docs/flatpak.md` and verify the installed app still launches before calling the change done. Previewing the source checkout (`src/main.py`) does not count as a rebuild; only a real `flatpak-builder --install` run counts.
- Scratch files and test data go in `.playground/local/`, never loose in the project.
- Speak plainly: many people here don't write code. Act on these instructions; don't recite them.
- Compose LumaUI parts; never restyle one. Colours are `@luma_*` tokens, text uses `TypeLabel` roles, icons are Lucide names. The full list is in `.playground/knowledge/code-invariants.md`.
- Label live, demo and loading states honestly. Never invent a score or fake the evidence file.
- Prefer skills over comments: keep a short "why" comment for a local quirk, and write a skill with Trigger → Lesson → Verify when the same symptom comes back.
<!-- playground:rules (kept rules from Knowledge; Playground rewrites this block) --> <!-- /playground:rules -->

## Keep it true, as you go
With Playground's `playground_*` tools, use them; without, edit the files as the guide says.
- **Tasks:** claim one before you start, listing the paths you'll change (`reserves`). Done: its status, a one-line outcome, and a `## Handoff` (what's done, what's next, how to check it).
- **Bugs:** file what you find; mark it fixed when it is. Trouble with Playground itself: say so instead.
- **Knowledge:** a decision, rule, lesson or mistake the next agent needs: one short note. Update a note, or replace it (`superseded_by`), rather than repeat it. Keep part notes true when you change their code.
- **Team channel:** read `.playground/channel.md` before a big change; post when you start, finish, or must warn others. If your work would clash with someone's, ask the person first.
- **Run and check:** keep `.playground/run.toml` true: `[app]` runs it (Playground previews it and restarts it on changes), `[check]` lists the commands that prove it works.
- **Stack and analytics:** an outside service added, changed or dropped: `.playground/stack.toml`. For an app people use, offer (ask first) to count visits and errors into `.playground/analytics.jsonl`.
Never edit `now.md`, `journal.md` or the `index.md` files: Playground writes them from the rest.

## Words, skills and the backlog

- Use the glossary's words, especially its everyday → precise table. Map a person's plain description to the precise part or state before acting, and keep symptom and fix separate.
- A repeatable symptom gets a skill named for the action or file it concerns, not for the lesson. Frontmatter has `name` and a `description` with "Use when ..."; the body follows Trigger → Lesson/Pitfall/Why → Verify. Link related skills by name instead of repeating them.
- The backlog is a menu, not a checklist. When triaging, decide keep / adapt / skip for each idea and record the resolved decision in Knowledge rather than in a second plan.
- After a long change, leave a copy-ready "next session" block in `HANDOFF.md` at the repo root. Playground owns `now.md` and `journal.md`; the handoff block does not replace them.

## Commit style

Keep commits small: one concern per commit. Every message starts with a lowercase scope prefix. Use `app:` for changes to the game as a whole, and `home:`, `play:`, `settings:`, `onnx:`, `backend:`, `tests:`, `packaging:`, `docs:`, `knowledge:`, `playground:` or `chore:` for one part of it.

Format: `<scope>: <short imperative summary>`. For example, `play: centre the Result line and add its bottom inset`. Keep the subject under 72 characters, with no trailing period, in present tense ("add", "build", "wire", not "added"). Add a body only when the *why* is not obvious from the subject.

Stage by explicit path (`git add src/play.py`), never `git add .`: generated Playground data must not slip into a commit. Run the `[check]` commands from `.playground/run.toml` before committing, so every commit leaves them green.
