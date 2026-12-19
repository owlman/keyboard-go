# Agent Programming Experiment and Development Record

The product goal of this project is a keyboard-only desktop Go game. Beyond the product itself, the repository also records an AI Agent programming capability validation experiment: requirements specification, independent coding, testing, public release, and maintenance iterations all leave traceable artifacts.

## Experiment Goals

- Verify whether an Agent can independently deliver a desktop application with full tests and a layered architecture under clear specification constraints.
- Verify whether specification-driven development, layer boundary checks, independent rule cases, and GUI keyboard flow tests jointly constrain implementation quality.
- Record the full journey from initial implementation, defect fixes, cross-platform packaging, to formal release, as a basis for maintenance and reuse.

## Traceable Artifacts

- [SPEC_EN.md](../SPEC_EN.md): product requirements, non-functional requirements, technical constraints, acceptance criteria.
- [ARCHITECTURE_EN.md](ARCHITECTURE_EN.md): layered architecture, dependency constraints, key flows.
- [TEST_PLAN_EN.md](TEST_PLAN_EN.md): test strategy, independent JSON rule case schema, acceptance mapping.
- [tasklist.md](../tasklist.md): phased task list, completion status, verification records (Chinese).
- [CHANGELOG.md](../CHANGELOG.md): version history.
- [RELEASE_EN.md](RELEASE_EN.md): release process and artifact verification.

Full conversations and phased experiment notes remain in the development workspace and are not distributed with the application package; this repository keeps only reproducible specs, code, tests, and release records.

## Current Conclusion

As of v1.0.0, the project has a runnable desktop application, cross-platform build artifacts, automated quality gates, and a formal release process. Future product iterations should prioritize feedback from real Go players rather than preemptively adding unvalidated features.
