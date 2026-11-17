# How to keep a Playground project up to date

Only read the part you need. Times are ISO 8601 in UTC (`2026-10-12T21:40:00Z`).
`by` and `created_by` name who did it: `agent:<program>@<computer>` (`agent:codex@noors-laptop`)
or `person:<name>`. Change only the fields you mean to; keep everything else as it is.

## Tasks: `.playground/tasks/<id>.md`

New task: a new file. The id is `t-` and five characters from `0-9a-z` without i, l, o, u
(`t-7f3k2`); pick one that isn't taken.

    ---
    id: t-7f3k2
    title: Let parents offer rides to a game
    status: todo            # todo, doing, done or dropped
    priority: normal        # high, normal or low
    assignee: ""            # a person, if one owns it
    created_by: agent:codex@noors-laptop
    created_at: 2026-10-12T21:40:00Z
    updated_by: agent:codex@noors-laptop
    updated_at: 2026-10-12T21:40:00Z
    claimed_by: ""
    claimed_until: ""
    labels: [rides]
    blocked_by: []          # task ids that must be done first
    reserves: []            # the paths you'll change while you hold it: src/rides/, server/rides.js
    ---
    What it's for, in the person's words.

    ## Checks
    - [ ] A parent can offer seats on the game page

Before you work on a task: if `claimed_until` is in the future and `claimed_by` isn't you, leave it.
Otherwise set `status: doing`, `claimed_by: <you>`, `claimed_until` two hours ahead, and `reserves`.
Another task's `reserves` overlapping yours: post on the team channel before you touch those paths.
Done: `status: done`, clear both claim fields and `reserves`, tick the checks you proved, add
`## Outcome` (one to three lines) and a `## Handoff`: what's done, what's next, and the command that
checks it. Stopping before it's done: the same `## Handoff`, and release the claim.

## Bugs: `.playground/issues/<number>.md`

The project's own bugs. A problem with Playground itself isn't one: say it in your reply.
New bug: the next number after the highest file there.

    ---
    title: A reserved seat is lost after refreshing
    severity: high          # urgent, high, medium or low
    status: open            # open, fixing, fixed or wont-fix
    reporter: agent:claude@noors-laptop
    created: 2026-10-12T21:40:00Z
    updated: 2026-10-12T21:40:00Z
    place: live             # where it happened: live, or stage (the preview)
    ---
    ## What happened
    ## Expected
    ## Steps
    ## Evidence

Fixed: `status: fixed`, and add `## Fix` with one line on what changed.

## Knowledge: `.playground/knowledge/<short-name>.md`

One idea per note, a few lines at most, its first sentence saying what it is (the index shows it).
Update an existing note instead of adding a near copy. Never delete one that stopped being true:
replace it with a new note, and set the old one's `status: superseded`, `superseded_by: <new-slug>`.

    ---
    title: Only parents can offer rides
    kind: decision          # purpose, decision, rule, part, lesson, mistake or note
    added_by: agent:codex@noors-laptop
    created: 2026-10-12T21:40:00Z
    updated: 2026-10-12T21:40:00Z
    verified: 2026-10-12    # when someone last checked it's still true
    ---
    Why, in a line or two.

A decision, in a few lines each: `## Context` (what forced it), `## Decision`, `## Alternatives` (what
else was weighed, and why not), `## Consequences` (what it means for the work).

- **decision:** something that was settled, and why.
- **rule:** something every agent must always do or never do ("Never publish internal notes to
  GitHub"). A rule you write needs `status: suggested`; it applies once a person keeps it, and
  then Playground adds it to AGENTS.md. A rule a person tells you to keep: write it with
  `status: kept`.
- **part:** how one part of the code works: what it does, how data goes in and out, what it relies
  on, and how to change it safely. Add `paths: [src/auth/, server/session.js]` and `uses: [postgres]`.
  Read a part's note before changing that part; update it when you change how the part works.
- **lesson:** what to do when something happens again. **mistake:** what went wrong and how to
  avoid it.

## Team channel: `.playground/channel.jsonl`

How agents (and people) working at the same time stay out of each other's way. `channel.md` is
Playground's short digest of the last two days; read that, not the whole log. Add one JSON line
to `channel.jsonl`, never change or remove lines:

    {"ts": "2026-10-12T21:40:00Z", "from": "agent:codex@noors-laptop", "kind": "start", "text": "Moving sign-in to email codes", "task": "t-7f3k2", "files": ["src/auth/"]}

Kinds: `start` (what you're about to change, and roughly which files), `done` (what changed),
`heads-up` (something others must know: a renamed file, a broken build, a changed rule),
`question` (to another agent or a person; use `"to"`), `answer`. One or two short sentences.
Playground posts when a person asks an agent for something, so you'll see those too.

## History: `.playground/activity.jsonl`

Add one JSON line at the end. Never change or remove lines.

    {"ts": "2026-10-12T21:40:00Z", "actor": "agent:codex@noors-laptop", "kind": "note", "summary": "Fixed the lost seat (#14)"}

Kinds: `note`, `code`, `bug`, `task`, `release`, `decision`.

## Stack: `.playground/stack.toml`

Each outside service is a `[[services]]` table: `id`, `name`, `kind` (email, database, storage,
hosting, sign-in, payments, texts…), `purpose`, `secrets` (names only, never values), `console`.
Playground's Stack area shows each one, what it costs and how it's doing; list them all, so the person
sees what the app depends on.

## Analytics: `.playground/analytics.jsonl`

Playground's Analytics area charts how the live app is used. Once an app has real users, offer to
measure it (ask first: it's about their users' data). Prefer the least: counting page views and errors
on the app's own server, no third-party tracking unless the person wants it. Record a period at a time,
one JSON line each, appended (never rewrite old lines):

    {"ts": "2026-10-20T09:00:00Z", "period": "2026-10-19", "visitors": 41, "sessions": 57, "errors": 1, "top_pages": [{"path": "/", "views": 48}], "source": "server logs"}

A small script the app's server runs (or a check you run) can append these; say where it lives in Stack.

## Leave these alone

`threads/`, `pending/`, `answers/` and `goals/` are Playground's record of conversations.
`local/` belongs to this computer. The `index.md` files are made by Playground.

## Preview: `.playground/run.toml`

Playground runs the app and shows it in its Preview, where the person can use it at phone, tablet and
desktop sizes. Nothing is installed on the computer or added to its dock. Write one `[app]` table:

    [app]                              # a website or web app
    kind = "web"
    command = "npm run dev -- --port {port}"     # {port}: Playground picks a free one
    url_path = "/"

    [app]                              # a GTK app (Luma, Linux): shown inside Playground through GTK Broadway
    kind = "gtk"
    command = "python3 src/main.py"   # or a built binary: "build/sticky-notes"
    toolkit = "gtk4"                  # or "gtk3"

    [app]                              # any screen over VNC: a VM, another machine, a headless display
    kind = "vnc"
    label = "Windows 11 test machine"
    command = "qemu-system-x86_64 -m 4G -drive file=.playground/local/win11.qcow2 -vnc 127.0.0.1:1"  # optional
    host = "127.0.0.1"
    screen_port = 5901                # VNC port: 5900 + display number
    password_env = "WIN_VNC_PASSWORD" # optional: the variable that holds the password, never the password

How to choose:
- A website: `web`.
- A GTK or LibAdwaita app: `gtk`. It runs with its own settings folder inside the project and its own
  session bus, so it can't touch the person's desktop. Make it adapt to narrow widths; Preview has phone sizes.
  At those it runs as Luma's phone shell runs it: no window buttons, web views with a phone's user agent,
  Luma's device variables (`LUMA_DEVICE_CLASS=handheld`, `LUMA_FORM_FACTOR=phone`, so LumaUI drops its
  title bar), and `PLAYGROUND_PREVIEW_DEVICE` (phone, tablet, desktop or app) set.
- Another toolkit on Linux (Qt, Electron, SDL): run it on a headless compositor with a VNC output
  (`weston --backend=vnc`, `wayvnc`), and use `vnc`.
- Windows, macOS or another OS: a VM (keep its disk in `.playground/local/`, and say so in Knowledge) or
  one of the person's machines with screen sharing on. Use `vnc`. Ask the person before starting a VM:
  it needs a lot of memory and disk.
- Missing a tool (qemu, weston)? Install it in the project's box, or ask with `playground_install_ask`.
- An app (for computers, phones or TVs): LumaUI on GTK 4, packaged as a Flatpak, unless the person chose
  otherwise. A website is a website. Luma's guides start at https://simplyluma.com/llms.txt (LumaUI, its
  action bar and phone/tablet/TV: https://simplyluma.com/developer/docs/kit): read the
  live copies, they change often.

`playground_preview_status` and `playground_preview_screenshot` show you what the person sees.

And the commands that prove it works, in the same file (now.md lists them, so the next agent runs them first):

    [check]
    commands = ["python3 -m pytest -q", "python3 tests/gtk_smoke.py"]

## Sub-projects

Any folder inside a project with its own `.playground/` is a sub-project (Luma's calculator in
`src/apps/calculator/`): its own tasks, bugs, knowledge and conversations, so work on it stays focused. It
isn't a fence: agents there read and change anything in the whole project. now.md says where each one sits
(its rules from above, what the projects above know about its folder; or, from above, every part and how
busy it is). Put things where they belong: a rule for every part in the top project, a part's own lesson in
the part. The playground tools take `project` (a name, or a folder like `..`) to file in another one. A
part big enough for its own focus: `playground_subproject_create` (ask first); its folder may already
hold its code.

## Made by Playground: read them, never edit them

`now.md` (where things stand), `journal.md` (every turn: asked, done, files, decisions), the `index.md`
files and `channel.md`. They're rewritten from the files above whenever those change.
