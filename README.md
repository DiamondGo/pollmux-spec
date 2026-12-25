# pollmux-spec

Specification of the **pollmux wire protocol**: a reliable, ordered,
full-duplex byte stream carried over HTTP long polling, streamed HTTP
bodies, or a WebSocket, with optional resumption across transport failures.
A yamux session normally runs on top.

This repository is the single source of truth for the protocol. It contains
no implementation.

| Document | Content |
|---|---|
| [PROTOCOL.md](PROTOCOL.md) | the transport protocol |
| [YAMUX_PROFILE.md](YAMUX_PROFILE.md) | constraints on the yamux session carried over it |
| [CAPABILITIES.md](CAPABILITIES.md) | registry of negotiated capabilities |
| [COMPATIBILITY.md](COMPATIBILITY.md) | implementations and what they support |
| [GOVERNANCE.md](GOVERNANCE.md) | how the protocol changes, versioning, how implementations pin it |
| [CHANGELOG.md](CHANGELOG.md) | revision history |
| [`vectors/`](vectors/) | normative test vectors |

## Versions

- Wire: `protocol_version: 1`.
- Specification revision: **1.0.0-draft** (not yet tagged).

## Implementations

- [pollmux](https://github.com/DiamondGo/pollmux) — Go, reference
  implementation (client and server).
- [pollmux-py](https://github.com/DiamondGo/pollmux-py) — Python, in
  development.
- [pollmux-rs](https://github.com/DiamondGo/pollmux-rs) — Rust, in
  development.

Applications built on pollmux define their own protocols on top; for example
[HttpBroker](https://github.com/DiamondGo/HttpBroker) documents its tunnel
protocol in `docs/PROTOCOL.md`.

## Writing a new implementation

1. Read [PROTOCOL.md](PROTOCOL.md) §18 and pick a conformance level. L0
   (batch only) interoperates with every server.
2. Pin a revision and copy the vectors as described in
   [GOVERNANCE.md](GOVERNANCE.md).
3. Make your encoder and decoder pass every vector in [`vectors/`](vectors/).
4. Test against the reference server, `pollmux-testserver` from the pollmux
   repository.

## License

[MITNC-1.0](LICENSE).
