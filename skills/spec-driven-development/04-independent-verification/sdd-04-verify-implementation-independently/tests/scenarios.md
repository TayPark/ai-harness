# Manual behavior scenarios

## Existing report

Given `verification-report-1.md` already exists from a failed verification, write the next result to `verification-report-2.md` and leave the first report unchanged.

## Report path conflict

Given the chosen report path appears between the check and the write, do not overwrite it. Return a path conflict and report inline.

## Unsafe report path

Given a workflow record or report path that escapes the repository directory through traversal or a symlink, reject it before writing. Do not create or change a file outside the workflow directory.
