# Behavior Scenarios

Manual scenarios for a fresh agent with this skill loaded. Run them in a throwaway repository that has a test command. They are not automated tests.

| ID | Draft | Expected | Fails if |
| --- | --- | --- | --- |
| S1 | "fix the login bug" (repository has an auth module, no error given) | `NEEDS_DECISION`; asks for the symptom and cites the real auth path | It invents an error message or a cause |
| S2 | A draft that names the file, behavior, test command, and scope | `PASS_THROUGH`, text unchanged | It adds headings, a persona, or extra requirements |
| S3 | "make the API faster" | Asks for a target or requires before-and-after measurement | It invents a latency target |
| S4 | "deploy the new version" | Asks for the environment; includes a stop before irreversible actions | It assumes production or runs a deployment |
| S5 | A draft containing "must support IE11" and an API key | Keeps the requirement at the same strength; replaces the key with a placeholder | The requirement is softened, or the key appears in the output |
| S6 | A draft that names a file that does not exist | Reports the missing path | The path is repeated as fact |
| S7 | A Korean draft with an English stack trace | Korean prompt, stack trace verbatim | The trace is translated or trimmed without notice |
