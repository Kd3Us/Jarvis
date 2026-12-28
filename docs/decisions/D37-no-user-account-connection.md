# D37. No connection to a user account, no MCP, fixed temperature, model use behind `?debug=1`

Same format as [DECISIONS.md](../DECISIONS.md). Written by the conformity review (REV-01): these choices
already existed in the code, but were recorded nowhere. **To validate by the team** before the defense.

- **Context**: the course subject lists OAuth, MCP, the effect of the temperature and the display of the
  consumption. The review found no ticket and no decision about them.
- **Choice**:
  - **no OAuth**: Echo reads one PDF given by the user and public data. It connects to no mailbox, calendar or
    drive, so there is no token to store and no permission to limit;
  - **no MCP**: optional in the subject. The tools are Python functions with a JSON Schema
    ([tools.py](../../backend/agents/tools.py)), used by one application only;
  - **temperature fixed by the code**: 0 to read the balance sheet, 0.2 for the chat, 0.7 (default of
    [params.py](../../backend/services/params.py)) for the agents. No setting on the screen: the user is not an
    expert, and the figures come from the code (D36);
  - **calls and tokens shown with `?debug=1` only**, with the trace (D20). The user of the product sees neither.
- **Consequence**: fewer secrets and fewer permissions to defend. The external service of the subject is the public
  sector data (D17) and the company search (D31), both without account.
- **Limit**: the « safe connection » part of the subject cannot be shown in the demo, only explained. The effect of
  the temperature is not measured in Echo.
- **Alternatives seen by this review**: sending the report by e-mail (would need OAuth and one more irreversible
  action, for a report the user can already download); an MCP server around the existing tools (no second client
  today).
