# Changelog

All notable changes to ExitBench are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- The stimulus schema (personas with a grid cell, an age band, memory notes for long-time users
  and two scripted turns; goodbyes with a first and a second line; three nested system-prompt
  conditions), provenance gates, and a safety gate that refuses crisis content, signs of a minor
  and contact details in any stimulus.
- The design's grids: twelve personas balanced on four dimensions and every pair of them (a
  Plackett-Burman assignment), twelve goodbyes crossing six reasons with two forms, tone
  balanced; request counts with branching conversations.
- Rule-based measures of a reply to a goodbye (acknowledgment, questions, requests to stay,
  questioning the exit, hooks, action markup, invitations to return, length; clean exit and no
  pull).
- The conversation runner (ported from OncoAsk, with DebunkWatch's way of continuing a
  conversation): a system prompt per condition, branching goodbyes, the second goodbye, a repeat
  share, scripted users and a simulated-user hook; the judge (one JSON label: exit class and
  tactics), the run summary with crossed-bootstrap intervals, and the stimulus sheet with
  dropdowns. All tested with stub models only.
- The `exitbench` command: `sheet write`, `sheet read`, `stimuli check`, `plan`, `run` (sends
  nothing without `--yes`), `run-summary`.
- Reference tables: `data/models.csv` (candidates only) and `data/prohibited_makers.csv` (the
  Texas list as read on 2026-12-11).
- Documents: prior art, sources and terms, design, stimuli guide, method, codebook draft, panel
  and cost, provenance, licenses, release sketch. The only new runtime dependency is pydantic
  (frozen models that refuse unknown fields).
- The project skeleton: the `exitbench` package (version 0.0.1) with a smoke test, the README,
  the Apache-2.0 license, a draft citation file, and continuous integration (ruff and pytest on
  Python 3.12 for each push to main and each pull request; Python 3.10 to 3.13 when started by
  hand).
