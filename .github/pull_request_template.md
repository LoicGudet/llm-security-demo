<!--
Title: feature|bug|maintenance: CB-<n>: <title>
Example: feature: CB-142: train booking
-->

## Summary

<!-- What changes and why. Link the Jira story. -->

## Checklist

- [ ] **Invariants touched:** none / list them (authorization in tools, server-side prices, guards always on, bounded loop, untrusted history, no secrets in prompt)
- [ ] **Linked ADR:** `docs/adr/NNNN-...` (required for a change under `src/lib/security/` or `src/lib/server/tools/`; otherwise write "n/a")
- [ ] Threat model updated if a guard or a tool changed (`docs/security/threat-model.md`)
- [ ] Tests added or updated, and mapped to the acceptance criteria
