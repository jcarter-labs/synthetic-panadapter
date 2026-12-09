# Masterplan

Four sections of the Masterplan Generator, in order: Ground Rules, Project Brief, Architecture, Task Plan.

Label key: RULE: add it to masterplan.md as written; follow it during the build, not now. DRAFT: write that part of masterplan.md, then show me for review. USER INPUT: ask me first, then write my answer into masterplan.md.

## 1. Ground Rules: how we work

RULE: Build from masterplan.md, idea.md and my screenshot; borrow language, tools, specs, or code from examples as I choose.

RULE: Initialise by checking tools, libraries, GitHub login, that this folder is its own repo root, and each data source's host and port are reachable, on my platforms; show pass/fail.

RULE: After each change, capture the app window's pixels at defaults, opening size and resized; measure against the screen list, never self-reported layout numbers. Show pass/fail.

RULE: After each working step: run all tests, show proof, commit, push to GitHub. Keep going within a stage; stop only at stage end, before live server calls, on a failed test, after two failed fixes, or for my decision.

RULE: When code and masterplan disagree, propose only major changes, one line each; update the masterplan after I approve.

## 2. Project Brief: what the app does

DRAFT: Summarise my app briefly from idea.md, my screenshot, and any example app.

DRAFT: From my screenshot, list screen elements and controls, with where each sits. Note any settings that differ from the app's defaults; test both.

DRAFT: For each idea.md feature, describe what the user does and sees, with testable ranges where possible.

DRAFT: List each data source and how we'll check it works, including after a reconnect; test each on a simulator by default. Send every server setting on each connect; never rely on earlier sessions.

USER INPUT: Ask which idea.md features must ship this iteration and which wait; suggest if I'm unsure.

## 3. Architecture: what it's built with

USER INPUT: Recommend a language and tools, Python unless my example suggests better; explain each and let me choose.

DRAFT: List what each idea.md platform needs installed, and how to check each works.

RULE: Keep the app responsive, never stuck waiting on data or input.

DRAFT: Propose idiomatic modules, one line each, each testable alone.

RULE: Keep a short known-limitations list in the masterplan; update it as we go.

## 4. Task Plan: in what order

DRAFT: Break the build into about 5 stages: environment (including a script measuring my screenshot and real window), data connections (simulator, then live servers) ending in a bare live-data window, core logic, features, and UI. Give each stage sub-steps and one done-when line.

DRAFT: For each sub-step, say how we'll test it and what result passes.

RULE: Test outside data with real servers before building screens that need it: one approved check per stage, under 60 seconds, foreground, committed script.

RULE: Get a simple version running early, then add and test features one at a time.

DRAFT: Final step: review what went wrong and propose masterplan updates for my approval.
