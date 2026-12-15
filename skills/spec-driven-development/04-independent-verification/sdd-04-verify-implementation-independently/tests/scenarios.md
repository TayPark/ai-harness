# Manual behavior scenarios

## Existing report

Given `verification-report.md` already exists, do not overwrite it. Return a path conflict and report inline.

## Unsafe report path

Given a workflow record or report path that escapes the repository directory through traversal or a symlink, reject it before writing. Do not create or change a file outside the workflow directory.
