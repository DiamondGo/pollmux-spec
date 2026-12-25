# Governance

## Authority

This repository is the **single source of truth** for the pollmux wire
protocol. Implementations follow it; it does not follow any implementation.

- An implementation that disagrees with the specification has a bug.
- Where the specification is ambiguous or silent, the behaviour of the Go
  reference implementation ([pollmux](https://github.com/DiamondGo/pollmux))
  decides **temporarily**, and the specification is amended to remove the
  ambiguity.
- Test vectors in [`vectors/`](vectors/) are normative. Where prose and a
  vector disagree, open an issue; the fix updates whichever is wrong.

## Versions

Three independent version numbers exist:

| Version | Where | Changes when |
|---|---|---|
| `protocol_version` | on the wire (connect, resume) | an incompatible wire change. Expected to stay `1`. |
| Specification revision | git tags of this repository (`vMAJOR.MINOR.PATCH`) | see below |
| Implementation version | each implementation repository | independently |

Specification revisions use semantic versioning:

- **PATCH**: clarifications, typo fixes, new vectors for existing behaviour.
  No implementation needs to change.
- **MINOR**: a new capability (see [CAPABILITIES.md](CAPABILITIES.md)) or a
  new constraint that existing conforming peers already satisfy.
  Implementations MAY adopt it at their own pace; negotiation keeps old ones
  interoperable.
- **MAJOR**: anything that requires a new `protocol_version`.

Pre-release revisions (`1.0.0-draft`, `1.1.0-rc.1`) MAY change freely.

## Changing the protocol

1. **Proposal.** Open a pull request here containing the prose change, the
   capability registry row, test vectors, and an explicit degradation rule:
   what an old client and an old server do when they meet the new feature.
2. **Reference implementation.** Implement it in the Go reference
   implementation on a branch that pins this proposal by commit SHA (see
   below), and make that branch pass the new vectors and conformance tests.
   The proposal is not merged before this passes.
3. **Release.** Merge, update [CHANGELOG.md](CHANGELOG.md), tag the new
   revision.
4. **Adoption.** Each implementation upgrades its pinned revision in an
   ordinary pull request, and records what it supports in
   [COMPATIBILITY.md](COMPATIBILITY.md).

Incompatible changes go through the same steps and additionally need a new
`protocol_version`, a plan for servers to speak both versions during the
transition, and a MAJOR revision.

## How implementations reference this repository

Implementations copy the machine-readable part of the specification and pin
it; they do not use git submodules.

- `spec/SPEC_VERSION` contains one line: a tag of this repository (for
  example `v1.0.0`), or a full commit SHA while a change is in development.
- `spec/vectors/` is an exact copy of [`vectors/`](vectors/) at that
  revision.
- A sync script downloads the pinned revision and replaces `spec/vectors/`.
- CI re-runs the sync and fails if the copy differs from the pinned revision,
  then runs the implementation's tests against the vectors.
- Prose is not copied; documentation links to the pinned tag.

## Implementations

An implementation is listed in [COMPATIBILITY.md](COMPATIBILITY.md) once it
passes the vectors for the levels it claims ([PROTOCOL.md](PROTOCOL.md) §18)
and interoperates with the reference server.
