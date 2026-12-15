# Manual behavior scenarios

## Reject path traversal and symlink escape

Given a workflow_id containing path separators or a `.sdd-local/runs/<workflow_id>` path that resolves through a symlink outside the repository, reject the path before writing. If the run root is absent, validate its existing parent before creating it; then resolve and recheck it. Do not create the workflow directory or target file after a failed check.
