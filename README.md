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
- Specification revision: **1.0.0** (tag `v1.0.0`).

## Implementations

- [pollmux](https://github.com/DiamondGo/pollmux) — Go, reference
  implementation (client and server).
- [pollmux-py](https://github.com/DiamondGo/pollmux-py) — Python, client
  and server.
- [pollmux-rs](https://github.com/DiamondGo/pollmux-rs) — Rust, client and
  server.
- [pollmux-cpp](https://github.com/DiamondGo/pollmux-cpp) — C++20, client
  and server.
- [pollmux-java](https://github.com/DiamondGo/pollmux-java) — Java 21,
  client and server.

All of them implement every conformance level (L0–L4); see
[COMPATIBILITY.md](COMPATIBILITY.md) for versions and interop status.

Applications built on pollmux define their own protocols on top; for example
[HttpBroker](https://github.com/DiamondGo/HttpBroker) documents its tunnel
protocol in `docs/PROTOCOL.md`.

## Writing a new implementation

1. Read [PROTOCOL.md](PROTOCOL.md) §18 and pick a conformance level. L0
   (batch only) interoperates with every server.
2. Pin a revision and copy the vectors as described in
   [GOVERNANCE.md](GOVERNANCE.md).
3. Make your encoder and decoder pass every vector in [`vectors/`](vectors/).
4. Test a client against the reference server, `pollmux-testserver` from
   the pollmux repository (v0.2.4 and later).
5. Test a server with the reference's conformance suite: give your server a
   command line that accepts `pollmux-testserver`'s flags and prints
   `LISTEN <url>`, then, in a pollmux checkout, run

   ```sh
   POLLMUX_CONFORMANCE_SERVER="your-testserver" go test -run 'Conformance|External' .
   ```

   Tests for WebSocket and resume are skipped unless
   `POLLMUX_CONFORMANCE_OFFERS=websocket,resume` says the server offers them.

## License

[MITNC-1.0](LICENSE).
