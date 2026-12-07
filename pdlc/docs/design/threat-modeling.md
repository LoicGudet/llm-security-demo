# Threat modeling

> **Objective.** Identify the threats a design introduces, and record how each one is mitigated or accepted, as part of the design.
> **Phase.** Design.

## When this applies

When a service or feature is designed, takes on new data, adds a trust boundary or an external API, or changes authentication or authorization.

## Principles

- **Security is decided at design time.** A threat found after the code is written costs more to mitigate and is more likely to ship unaddressed.
- **An accepted threat needs a recorded reason.** Without one, the next review cannot see the decision and the risk stays open.
- **A mitigation is real once it is verified.** The abuse cases of the model are the negative scenarios that QA turns into tests.

## Control points

- [ ] **threat-modeling-01 (MUST)** — Security requirements for a change are identified during design, recorded with the design, and updated as the design evolves. → `k-threat-model`
- [ ] **threat-modeling-04 (MUST)** — Each identified threat has a mitigation, or an acceptance with a recorded justification. → `k-threat-rows`
