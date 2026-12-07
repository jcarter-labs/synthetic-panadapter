# Greenfield rules — no outside contamination

Load these at the start of a fresh session: `@greenfield-rules.md`.
This session is a clean test of `specs/masterplan.md`. Nothing from outside
this project may shape the build. These rules override every other
instruction that grants wider reading, including `~/Projects/CLAUDE.md` Scope.
They never override `~/Projects/CLAUDE.md` Guardrails.

## Rules
1. **GitHub:** Read and write only `jcarter-labs/synthetic-panadapter`.
   Never list, view, search, clone or fetch any other repo, gist or
   organization, in `jcarter-labs` or elsewhere.
2. **Local files:** Read and write only inside `~/Projects/synthetic-panadapter`
   and the session scratchpad. Never list, search or read anything else under
   `~/Projects` (including `archived-synthetic-panadapter`), and never read any
   `~/.claude/projects/` session log or memory besides this project's own.
3. **No outside hints:** The only inputs are `specs/`, `figures/`,
   `CLAUDE.md` and this file. If something is missing, stop and ask me; never
   look for it elsewhere, and never search to find out what exists elsewhere.
4. **Connectors:** Web search, web fetch and browser tools may be used for
   research without asking. They never touch `jcarter-labs` repos other than
   `synthetic-panadapter`, and they never look up this project's own earlier
   builds. No Gmail, Drive, Docs, Sheets, Slides, Calendar or artifacts unless
   I approve a specific call. Live connections from the app's code (e.g. the
   NC7J cluster) stay under the `~/Projects/CLAUDE.md` Guardrails: approved
   each time, foreground, ≤60 s, committed script.
5. **Subagents:** Rules 1–4 bind every subagent. Quote them in each subagent
   prompt.
6. **Paths:** Every search command (`grep -r`, `find`, `ls`, Glob, Grep) names a
   path inside this project. No search from `~`, `~/Projects` or a drive root.
7. **On a near-miss:** If a command would touch anything outside the project,
   do not run it. Tell me the command and why it was needed, then wait.

## First reply
Confirm in at most 5 bullets that you understand rules 1–7. Name the one
folder and the one repo you may use. Then wait for my go-ahead.
