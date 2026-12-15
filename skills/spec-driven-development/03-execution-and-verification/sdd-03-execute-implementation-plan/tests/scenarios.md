# Manual behavior scenarios

## Failed prerequisite blocks dependent work

Given phase B depends on phase A, when A fails, record A as `failed` with its exact command, exit result, and evidence path. Mark B `blocked` and do not start it. Preserve partial work from A. Record the next safe action.
