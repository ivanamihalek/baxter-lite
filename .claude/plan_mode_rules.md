# Plan Mode Rules

- When generating or saving plans in Plan Mode, you MUST write the plan file directly into the project directory under `./.claude/plans/`.
- Do NOT save plans to the global default `~/.claude/plans/` directory.
- When instructed to execute a plan from  `./.claude/plans/` directory, use that plan only. Ignore all other plans in `./.claude/plans/`.
- Optimize the plan instructions for  prompting, especially caching 
  efficiency - group the needed files and prepend `@` to each file, stripping down the quotes if present,
  for example (this example is not from this repo):
```txt
  > I'm refactoring the payment processing. The current flow is in:
  @src/services/payment.ts (main logic)
  @src/api/stripe.ts (payment provider integration)
  @src/models/Transaction.ts (data model)
```
- When asked to write a multistep plan,
  - write each step into its own Markdown file
  - make each step independently testable
  - write each step without referring to any of the  later steps, 
    and refer to a previous step only for the reasons other than context - each step file should have its own context defined
  - do not include any of the step files in the master plan
  - in the master plan, provide column in te table of the implementation steps indicating which step is done, and which ones are pending
  - after it is done, each step should write in its own plan file the places of departure from the original plan,
    failures to reproduce, and failures to implement; it should also fill its column with "done" in the master plan file
