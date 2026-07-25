# Coolify Skill Eval

## Representative Input

```text
I have another repo and want to run it on the Hetzner box in Coolify. Make sure it survives restarts, add a daily scheduled job, and document how future agents should operate it.
```

## Criteria

Score each dimension 1-10. The skill passes when every score is at least 7 and no critical ambiguity remains.

- Goal fit: Does the skill tell an agent how to deploy and operate a service through Coolify?
- Specificity: Are host access, Coolify inspection, deployment modes, persistence checks, and scheduled tasks concrete enough to execute?
- Completeness: Does it cover project-side files, secrets, API caution, verification, and documentation?
- Simplicity: Does it avoid unnecessary machinery and keep Coolify as the source of truth?
- Resolvability: Would trigger phrases like "deploy this with Coolify" or "run this on the Hetzner box" route here?
- Testability: Can a future agent verify success with commands and observable endpoints?
- Portability: Can another project copy the skill and add its own deployment reference without relying on Mneme chat history?

## Latest Review

```text
Goal fit: 9
Specificity: 8
Completeness: 8
Simplicity: 8
Resolvability: 9
Testability: 8
Portability: 8

Result: Passed. No critical ambiguity remains.
Improvements applied: added complete frontmatter, explicit phases, deployment-mode guidance, filing rules, API cleanup guidance, and a generic deploy-new-service reference.
Known gaps: API token automation is intentionally described as a guarded workflow instead of a copy-paste script to avoid baking fragile Coolify internals and secret handling into the skill.
```

## Routing Smoke Cases

These user phrases should route to this skill:

- "deploy this with Coolify"
- "run this repo on the Hetzner box"
- "is this served from Coolify?"
- "will files survive restart?"
- "add a Coolify scheduled task"
- "document this Coolify deployment"
- "what is running on 100.67.235.43?"

These user phrases should not route here unless Coolify deployment/operations are involved:

- "write a Dockerfile for local development"
- "query the Fluree ledger"
- "set up Cloudflare DNS"
- "review this backend implementation"
