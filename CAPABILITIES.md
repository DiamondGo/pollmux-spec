# Capability Registry

Every optional protocol feature is negotiated by fields in the connect
exchange ([PROTOCOL.md](PROTOCOL.md) §5–§6). This registry records each one,
when it entered the protocol, and how a peer that does not know it degrades.

New features are added here, never by changing the meaning of an existing
field. `protocol_version` stays `1` for as long as every change can be
expressed this way (see [GOVERNANCE.md](GOVERNANCE.md)).

"Reference version" is the first [pollmux](https://github.com/DiamondGo/pollmux)
Go release that implemented the feature; all of them predate this
specification, which first described them in revision 1.0.0.

## Connect request fields

| Field | Spec revision | Reference version | Feature | If the server does not know it |
|---|---|---|---|---|
| `protocol_version` | 1.0.0 | v0.1.0 | version check | — (always known) |
| `meta` | 1.0.0 | v0.1.0 | application metadata | — (always known) |
| `prefer_stream_mode` | 1.0.0 | v0.1.0 | streamed download (§11) | batch download |
| `prefer_stream_upload` | 1.0.0 | v0.1.2 | streamed upload (§12) | batch upload |
| `prefer_websocket` | 1.0.0 | v0.1.4 | WebSocket transport (§13) | HTTP directions as negotiated |
| `prefer_resume` | 1.0.0 | v0.2.0 | resumable sessions (§14) | non-resumable session |
| `batch_resume` | 1.0.0 | v0.2.3 | resumable batch directions (§14.7) | resume only for WebSocket or two-way stream |
| `poll_interval_ms` | 1.0.0 | v0.2.3 | detached-cap accounting for resumable pure batch (§15.3) | ignored |

## Connect response fields

| Field | Spec revision | Reference version | If the client does not know it |
|---|---|---|---|
| `protocol_version`, `session_id`, `limits`, `meta` | 1.0.0 | v0.1.0 | — |
| `poll_mode` | 1.0.0 | v0.1.0 | client never asked; field is `"batch"` |
| `upload_stream_mode` | 1.0.0 | v0.1.2 | client never asked; field is empty |
| `transport` | 1.0.0 | v0.1.4 | client never asked; field is empty |
| `resumable` | 1.0.0 | v0.2.0 | client never asked; field is false |
| `batch_resume` | 1.0.0 | v0.2.3 | client never advertised; field is false |

## Limits fields

| Field | Spec revision | Reference version | Present when |
|---|---|---|---|
| `max_send_bytes`, `poll_timeout_ms`, `session_timeout_ms`, `poll_buffer_bytes` | 1.0.0 | v0.1.0 | always |
| `heartbeat_interval_ms`, `stream_max_duration_ms` | 1.0.0 | v0.1.0 | a streamed direction or WebSocket |
| `resume_grace_ms` | 1.0.0 | v0.2.0 | resumable |

## Request headers

| Header | Spec revision | Reference version |
|---|---|---|
| `X-Send-Only`, `X-Receive-Only`, `X-Local-Health` | 1.0.0 | v0.1.0 |
| `X-Send-Stream` | 1.0.0 | v0.1.2 |
| `X-Send-Stream-Probe` | 1.0.0 | v0.1.3 |
| `X-Send-Offset`, `X-Recv-Offset` | 1.0.0 | v0.2.3 |

## Frame types

| Type | Name | Spec revision | Reference version |
|---|---|---|---|
| `0x01`–`0x04` | Data, Heartbeat, End, Gone | 1.0.0 | v0.1.0 |
| `0x05`–`0x06` | Ack, SeqData | 1.0.0 | v0.2.0 |

## Adding a capability

A proposal adds one row to the relevant tables, with a degradation rule that
leaves both an old client and an old server working unchanged. See
[GOVERNANCE.md](GOVERNANCE.md).
