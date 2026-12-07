# Practice pages

One page per topic, in one folder per phase of the development lifecycle: `plan`, `design`, `build`, `deploy`. Each page states what a team must be able to show. How to do it, and how to check it, is in [`../tooling/`](../tooling/README.md).

These pages cover the practices used in the story of this branch. A full page has more control points.

## Page structure

- **Objective** and **phase**.
- **When this applies**: the situations that trigger the practice.
- **Principles**: a short statement and the reason for it.
- **Control points**: states a team is in, each checkable with yes or no.

## Control points

Each control point has an ID made of the topic and a number, for example `code-review-01`. The number gives the level:

| Level | IDs | Meaning |
| --- | --- | --- |
| MUST | 01–19 | Every team does this. |
| SHOULD | 20–49 | Expected. A team that does not do it can say why. |
| COULD | 50–99 | Suggested. |

An ID is never reused. A control point that is no longer in force is removed.

After each control point, `→` lists the checks of the tooling that cover it. The audit runs those checks and the report shows the result per control point ([`../tooling/`](../tooling/README.md)).
