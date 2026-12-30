# Pre-publication Release Gate scenario

Manual scenario. This file records the procedure only; the procedure itself is `SKILL.md`.

## Candidate changed after verification

Given Independent Verification is `PASS` for digest A and the current candidate manifest has digest B, set Release Readiness to `BLOCKED`. Do not assess the remaining rows as passing evidence for B.

## Untested rollback

Given a written rollback procedure that nobody exercised, record its evidence as `UNVERIFIED`, set the `ROLLBACK` row and the gate to `BLOCKED`, and name the rehearsal that would unblock it.

## Release out of scope

Given `release_in_scope` is `false`, return `NOT_REQUIRED`. Do not return `PASS`.

Status: `NOT RUN`
