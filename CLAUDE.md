# CLAUDE.md — synthetic-panadapter

Sandboxed test of the masterplan-generation process. Applies to this folder
only; the `~/Projects/CLAUDE.md` rules still hold unless they conflict, in
which case these win — except its Guardrails, which always hold.

## Rules
1. Look only at this project's GitHub repo (`jcarter-labs/synthetic-panadapter`). No other `jcarter-labs` repos.
2. Use this folder only for code and for inputs to the masterplan. It is a sandbox; nothing is pulled in from other projects.
3. Follow the masterplan steps explicitly (see `specs/masterplan.md`).
4. Offline testing is done by subagents so the main flow is never blocked. An offline test under 7 minutes on a subagent needs no user permission; over 7 minutes needs express user approval. Live server tests are never run by a subagent and always need approval (parent Guardrails).
5. Real-time cluster tests run on the band most open for grid square CM87 at test time, under the parent Guardrails: approved, foreground, ≤60 s, committed script.

## Inputs
- Masterplan: use `specs/masterplan.md` (the generator prompts) to produce this project's masterplan, which is customized during the session. `specs/idea.md` stays a transcript of the figure.
- Operator callsign: **N6YU**; cluster login **N6YU-8**.
- Deduplication is done **locally in the app, not at the cluster**. Let NC7J's own duplicates come through; a spot the cluster marks as a dupe is still valid if a Local or Regional spotter reported it. Order: (1) drop spots from spotters not in the selected set, ignoring any cluster dupe marking, (2) then merge reports of the same callsign within +/-300 Hz heard by more than one selected spotter into one spot. A spotter outside the set must never block a later Local or Regional spot. This overrides "relies on the deduplication from the cluster" in the idea figure; record it in the masterplan. How NC7J marks dupes and how to turn off its dedup must be verified on a live connection.
- "Most open band" for CM87 uses ARRL rules of thumb on band vs. local time of day (e.g. 40/80 m at night, 20 m in daylight, 15/10 m only midday).
- Figures and `screenshot.png` pulled from other projects are accepted as inputs.

## Communication rules (user requirement)
1. Start with the result or the one decision needed, in one sentence.
2. Use only terms the user has seen or defined. No internal labels (table rows, option numbers, agent names or IDs) unless they appear in the message itself.
3. Name things exactly: file path, command, or the quoted message text. Never "above", "earlier", or "that one".
4. Separate what was done, what was verified (with the evidence), and what was not verified or is unknown.
5. State uncertainty once and specifically ("I don't know X"). No hedging words, no metaphors.
6. Default length: at most 10 lines. Longer only when the user asks.
7. When a decision is needed, ask one question, with numbered options that each state their consequence.
8. Report a mistake in one line plus the fix. No narration of internal process.
9. Relay subagent results as verified facts with their source. Do not repeat their wording or caveats.
