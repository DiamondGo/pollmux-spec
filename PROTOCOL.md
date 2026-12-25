# pollmux Wire Protocol

- **Protocol version:** 1 (`protocol_version: 1`)
- **Specification revision:** 1.0.0-draft
- **Reference implementation:** [`github.com/DiamondGo/pollmux`](https://github.com/DiamondGo/pollmux) (Go), v0.2.3 and later
- **Status:** Draft. This document describes the behaviour of the reference implementation; it does not change it.

The key words "MUST", "MUST NOT", "REQUIRED", "SHALL", "SHALL NOT", "SHOULD",
"SHOULD NOT", "RECOMMENDED", "MAY", and "OPTIONAL" in this document are to be
interpreted as described in [RFC 2119](https://www.rfc-editor.org/rfc/rfc2119)
and [RFC 8174](https://www.rfc-editor.org/rfc/rfc8174) when, and only when,
they appear in all capitals.

## Table of contents

1. [Overview](#1-overview)
2. [Terminology](#2-terminology)
3. [Endpoints](#3-endpoints)
4. [Common HTTP rules](#4-common-http-rules)
5. [Connect](#5-connect)
6. [Negotiation](#6-negotiation)
7. [Limits](#7-limits)
8. [Request headers](#8-request-headers)
9. [Batch transport](#9-batch-transport)
10. [Stream frame format](#10-stream-frame-format)
11. [Streamed download](#11-streamed-download)
12. [Streamed upload and the upload probe](#12-streamed-upload-and-the-upload-probe)
13. [WebSocket transport](#13-websocket-transport)
14. [Resumable sessions](#14-resumable-sessions)
15. [Session lifecycle](#15-session-lifecycle)
16. [Status codes](#16-status-codes)
17. [Timing constraints](#17-timing-constraints)
18. [Conformance levels](#18-conformance-levels)
19. [Non-wire recommended client behaviour](#19-non-wire-recommended-client-behaviour)
20. [Known implementation notes](#20-known-implementation-notes)

---

## 1. Overview

pollmux provides a **virtual connection**: a reliable, ordered, full-duplex
byte stream between a **client** and a **server**, carried over ordinary HTTP
requests (and optionally one WebSocket). It is designed to pass through
proxies, CDNs and firewalls that only allow outbound HTTP(S) from the client.

The protocol has three layers:

| Layer | Defined by | Content |
|---|---|---|
| Transport | this document | sessions, HTTP requests, frames, negotiation, resume |
| Multiplexing | [YAMUX_PROFILE.md](YAMUX_PROFILE.md) | a yamux session carried as the virtual connection's byte stream |
| Application | the application (e.g. HttpBroker) | roles, meta keys, what flows inside yamux streams |

pollmux does not interpret the bytes it carries and does not know which role
either end plays. Application semantics travel as an opaque string map,
`meta`, in the connect exchange (§5).

A session's byte stream has two **directions**:

- **upstream** (also *upload*): client → server.
- **downstream** (also *download*): server → client.

Each direction is carried independently by one of the following, chosen at
connect time (§6):

| Transport | Upstream | Downstream |
|---|---|---|
| batch | discrete send-only POSTs (§9) | discrete long-poll POSTs (§9) |
| stream | one long-lived framed POST request body at a time (§12) | one long-lived framed POST response body at a time (§11) |
| WebSocket | one WebSocket connection carries both directions (§13) | (same) |

HTTP directions are negotiated independently, so a session may, for example,
stream its downstream and batch its upstream. WebSocket replaces both.

Optionally a session is **resumable** (§14): a reliable byte layer with
offsets and acknowledgements sits between the application and the transport,
so the virtual connection survives the transport breaking.

## 2. Terminology

- **Session**: server-side state for one virtual connection, identified by a
  session ID. Created by connect, ended by DELETE, eviction, or server close.
- **Session ID**: opaque string assigned by the server.
- **Request in flight / attached**: an HTTP request (or WebSocket) currently
  being served for a session. A session with anything attached is never
  evicted for idleness.
- **Leg**: one long-lived request of a streamed direction, or one WebSocket
  connection. A streamed direction is a sequence of legs.
- **Rollover**: the planned end of one leg followed immediately by the next.
- **Detached**: a resumable session with nothing attached.
- **Reliable layer**: the resumable byte layer of §14.
- **Offset**: an absolute, 64-bit, unsigned byte position within one direction
  of a resumable session's byte stream, starting at 0.

## 3. Endpoints

All endpoints live under a **path prefix**, `{prefix}`, chosen by the server
deployment. Clients SHOULD default to `/tunnel`. `{id}` is a session ID.

| Method | Path | Purpose | Section |
|---|---|---|---|
| `POST` | `{prefix}/connect` | create a session | §5 |
| `POST` | `{prefix}/{id}/poll` | upload and/or download data (batch and stream) | §9, §11, §12 |
| `DELETE` | `{prefix}/{id}` | end a session | §15 |
| `GET` | `{prefix}/{id}/ws` | attach a WebSocket | §13 |
| `POST` | `{prefix}/{id}/resume` | resume handshake | §14 |

A server MUST serve `connect`, `poll` and `DELETE`. It MUST serve `ws` if it
ever negotiates WebSocket, and `resume` if it ever negotiates resumable
sessions.

## 4. Common HTTP rules

1. **HTTP version.** Any HTTP version that can carry a request body whose
   length is not known in advance (HTTP/1.1 chunked transfer coding, or
   HTTP/2+) is acceptable. Streamed upload (§12) requires one.
2. **Authentication.** If the deployment uses credentials, the client MUST
   send them on **every** request of the session — connect, poll, DELETE,
   WebSocket upgrade and resume — not only on connect. The reference
   implementation uses `Authorization: Bearer <token>`. Authentication is
   otherwise outside the scope of this protocol; the server MUST apply the
   same credential policy to all endpoints of §3.
3. **Redirects.** A client MUST NOT follow 3xx redirects. A 3xx is reported to
   the caller (deployments commonly redirect unauthenticated requests).
4. **Error bodies.** Non-2xx responses generated by pollmux carry a JSON body
   `{"error": "<human-readable message>"}` with `Content-Type:
   application/json`. The body is informative only; clients MUST NOT derive
   behaviour from its content. Responses generated outside pollmux (for
   example by authentication middleware) may have any body.
5. **Content types.** Clients SHOULD send `Content-Type: application/json` on
   connect and resume, and `application/octet-stream` on requests carrying
   session bytes. Servers do not rely on request content types.
6. **JSON.** All JSON documents are UTF-8 objects. Receivers MUST ignore
   unknown fields. An absent field has its documented default value
   (`false`, `0`, `""`, or empty map).
7. **Integers.** JSON integers in this protocol fit in a signed 64-bit
   integer, except offsets, which are unsigned 64-bit.
8. **Header flags.** Boolean request headers (§8) are true only when their
   value is exactly the string `true`; any other value or absence means
   false.

## 5. Connect

`POST {prefix}/connect` with a JSON body (`ConnectRequest`). The server MUST
accept bodies up to at least 64 KiB; the reference server rejects larger ones.
An empty body is treated as `{}` (and will then fail the version check).

### 5.1 ConnectRequest

| Field | Type | Default | Meaning |
|---|---|---|---|
| `protocol_version` | int | — | REQUIRED. MUST be `1`. |
| `meta` | map string→string | `{}` | Application metadata, opaque to pollmux. |
| `prefer_stream_mode` | bool | false | Ask for streamed download (§11). |
| `prefer_stream_upload` | bool | false | Ask for streamed upload (§12). |
| `prefer_websocket` | bool | false | Ask for WebSocket transport (§13). |
| `prefer_resume` | bool | false | Ask for a resumable session (§14). |
| `batch_resume` | bool | false | Capability: this client implements resumable **batch** directions (§14.7). Has no effect unless `prefer_resume` is true. A client that sets `prefer_resume` and implements §14.7 SHOULD set it. |
| `poll_interval_ms` | int | 0 | The client's idle pause between batch polls (§9.4). Used only by resumable pure-batch sessions (§15.3). |

### 5.2 Server processing

In this order:

1. Malformed JSON → **400**.
2. `protocol_version != 1` → **426**. The client MUST NOT retry with the same
   version (§19).
3. Authentication / application vetting of the request. Rejection → **401**
   by default, or any status the application chooses (the reference
   application uses **400** for invalid `meta`).
4. The server builds the session's meta: the client's `meta`, overlaid with
   any keys the application derives from credentials (server-derived keys
   win).
5. Negotiation (§6), session creation, and registration. The session is
   registered **before** the response is sent, so a poll that races the
   response still finds it.
6. If the application fails to set the session up → **500**, and the session
   is discarded.
7. **200** with a `ConnectResponse`.

### 5.3 ConnectResponse

| Field | Type | Meaning |
|---|---|---|
| `protocol_version` | int | `1`. |
| `session_id` | string | REQUIRED, non-empty. The reference server uses 32 lowercase hex characters (128 random bits); clients MUST treat it as opaque. |
| `limits` | object | Transport parameters, §7. |
| `meta` | map string→string | The session's final meta (§5.2 step 4). |
| `poll_mode` | string | Downstream mode: `"batch"` or `"stream"`. Empty or unrecognised MUST be treated as `"batch"`. |
| `upload_stream_mode` | string | `"stream"` if streamed upload was negotiated; empty otherwise. Anything other than `"stream"` MUST be treated as batch upload. |
| `transport` | string | `"websocket"` if WebSocket was negotiated; empty otherwise. |
| `resumable` | bool | true if the session is resumable (§14). |
| `batch_resume` | bool | true if resumable batch directions are available (§14.7). Only ever true when `resumable` is true and the request set `batch_resume`. |

### 5.4 Client validation

On a 200 the client MUST:

1. Fail if `session_id` is empty.
2. Fail with a protocol-version error if `protocol_version` is present,
   non-zero and not `1`.
3. Validate `limits` (§7.2).
4. If `transport == "websocket"`: require `heartbeat_interval_ms > 0`.
5. Otherwise, if either direction is streamed: require
   `heartbeat_interval_ms > 0` and `stream_max_duration_ms > 0`.
6. If `resumable`: require `resume_grace_ms > 0`; and, unless the transport
   is WebSocket, require `batch_resume == true` or both `poll_mode ==
   "stream"` and `upload_stream_mode == "stream"`. Otherwise fail.
7. Check the timing constraints of §17 that depend on its own settings.

On failure after a successful connect the client SHOULD send a best-effort
`DELETE` for the session it will not use.

## 6. Negotiation

The **server is the authority**: every `prefer_*` field is a request, and the
response states what was actually negotiated. A client that asks for
something the server does not offer gets the default, silently. This is what
lets old and new peers interoperate.

Let `S.stream` be whether the server offers streamed HTTP directions, `S.ws`
whether it offers WebSocket, `S.resume` whether it offers resumable sessions.

| Response field | Rule |
|---|---|
| `poll_mode` | `"stream"` iff `S.stream && prefer_stream_mode`, else `"batch"` |
| `upload_stream_mode` | `"stream"` iff `S.stream && prefer_stream_upload`, else empty |
| `transport` | `"websocket"` iff `S.ws && prefer_websocket`, else empty |
| `resumable` | iff `S.resume && prefer_resume && (transport == "websocket" \|\| batch_resume \|\| (poll_mode == "stream" && upload_stream_mode == "stream"))` |
| `batch_resume` | iff `resumable && request.batch_resume` |

Streamed download and streamed upload share one server-side switch but are
separate wire fields, so that a client which understands only streamed
download degrades cleanly against servers that also offer streamed upload,
and vice versa.

When `transport == "websocket"`, the client MUST use WebSocket (§13) and MUST
ignore `poll_mode` and `upload_stream_mode` (the server still reports them).

The negotiated modes are fixed for the life of the session. Requests that
contradict them are handled as described in §9.5.

## 7. Limits

### 7.1 Fields

`limits` is chosen by the server and handed to the client. A client MAY behave
more conservatively than these values but MUST NOT exceed them.

| Field | Present | Meaning | Reference default |
|---|---|---|---|
| `max_send_bytes` | always | Max bytes of session data in one upload unit: one batch upload body, one upload stream frame payload, or one upstream WebSocket message payload (§20.1). | 1 MiB |
| `poll_timeout_ms` | always | How long a batch long poll waits before answering 204. | 30 000 |
| `session_timeout_ms` | always | Idle time after which a non-resumable session with nothing attached is evicted. | 60 000 |
| `poll_buffer_bytes` | always | Max bytes of session data in one download unit: one batch poll response body, one downstream stream frame payload, or one downstream WebSocket message payload. | 256 KiB |
| `heartbeat_interval_ms` | if either direction is streamed, or WebSocket | Heartbeat cadence for streamed legs and WebSocket. | 10 000 |
| `stream_max_duration_ms` | as above | Nominal maximum lifetime of one streamed leg. Not used by WebSocket. | 45 000 |
| `resume_grace_ms` | if resumable | How long a detached resumable session is kept. | 30 000 (max 300 000) |

Absent fields are 0.

### 7.2 Client validation

The client MUST fail the connect if `max_send_bytes <= 0`,
`poll_timeout_ms <= 0`, or `session_timeout_ms <= 0`. If `poll_buffer_bytes
<= 0` the client SHOULD assume 262 144. Further checks are listed in §5.4.

### 7.3 Why the server decides

Values that must match on both ends are configured only on the server. A
conforming client therefore never sends an upload unit larger than
`max_send_bytes`, which lets the server treat an oversized upload as a
protocol violation (413, §9.3) rather than a condition to negotiate.

## 8. Request headers

| Header | Used on | Meaning |
|---|---|---|
| `X-Send-Only: true` | poll | Batch upload: body is session data; respond immediately (§9.2). |
| `X-Receive-Only: true` | poll | Download request: batch long poll (§9.1) or stream poll (§11). |
| `X-Send-Stream: true` | poll | Streamed upload leg (§12). Takes precedence over the two above. |
| `X-Send-Stream-Probe: true` | poll | Marks a streamed upload leg as the upload probe (§12.4). Always sent together with `X-Send-Stream: true`. |
| `X-Local-Health: ok` \| `down` | poll (download requests) | OPTIONAL application report, passed to the server application. pollmux does not interpret it. |
| `X-Send-Offset: <u64>` | resumable batch (§14.7) | Absolute offset of the first byte of the body. |
| `X-Recv-Offset: <u64>` | resumable batch (§14.7) | Cumulative acknowledgement of the opposite direction. |

Response headers used by the protocol:

| Header | Used on | Meaning |
|---|---|---|
| `X-Send-Offset` | resumable batch poll 200 | Absolute offset of the first byte of the body. |
| `X-Recv-Offset` | resumable batch 200 and 204 | Cumulative upstream acknowledgement. |
| `X-Accel-Buffering: no` | stream poll 200 | Best-effort hint to intermediate proxies not to buffer. |

## 9. Batch transport

Batch requests carry **raw** session bytes (no framing).

### 9.1 Batch download (long poll)

Request: `POST {prefix}/{id}/poll`, `X-Receive-Only: true`, empty body.

Server behaviour on a session whose `poll_mode` is `"batch"`:

- Waits up to `poll_timeout_ms` for downstream data. Once some data is
  available it MAY wait a short coalescing window (reference: 2 ms) for more.
- Data available → **200**, `Content-Type: application/octet-stream`, body
  = 1 to `poll_buffer_bytes` bytes of the downstream stream, in order.
- Timeout with no data → **204**, no body. This is the normal idle heartbeat
  and MUST NOT be interpreted as closure.
- Session closed while waiting, or already closed → **410**.

Client behaviour:

- A 200 body is appended to the downstream byte stream. An empty 200 body is
  treated as no data.
- The client MUST keep **at most one** batch download request in flight per
  session, and SHOULD issue the next one immediately after a response
  (subject to §9.4).
- The client MUST NOT read more than `poll_buffer_bytes` from a 200 body.

### 9.2 Batch upload

Request: `POST {prefix}/{id}/poll`, `X-Send-Only: true`, body = the next
1 to `max_send_bytes` bytes of the upstream stream.

- Server appends the body to the upstream byte stream and answers **200**
  immediately. It never waits for downstream data.
- The client MUST keep **at most one** batch upload request in flight per
  session, and MUST send chunks in stream order: two concurrent uploads
  could be applied out of order.
- The client SHOULD coalesce back-to-back writes into one request (reference:
  2 ms window at the start of a burst; while a request is in flight, further
  writes accumulate and go out in the next request).
- The client MUST treat 200 and 204 as success, and SHOULD bound each upload
  request (reference: 15 s).

Uploads and downloads are independent requests, so neither direction
head-of-line-blocks the other.

### 9.3 Oversized upload

If a request body exceeds `max_send_bytes`, the server closes the session
(reason: protocol violation) and answers **413**. The client MUST treat 413 as
fatal for the session and SHOULD report it as a bug rather than retry with a
smaller chunk.

### 9.4 Poll interval

A client MAY pause between an idle (204) poll and the next one. The reference
default is 0, and it is RECOMMENDED: waiting belongs in the server's long
poll. The pause MUST satisfy §17.

### 9.5 Request routing on a non-resumable session

For completeness, the reference server routes a `poll` request on a
non-resumable session as follows. Conforming clients only use the first three
forms.

1. `X-Send-Stream: true` → streamed upload leg (§12), regardless of whether
   streamed upload was negotiated.
2. Otherwise the body (if any) is read, bounded by `max_send_bytes` (§9.3),
   and appended upstream.
3. Then, `X-Send-Only: true` → **200**.
4. Otherwise, if `poll_mode` is `"stream"` → stream poll (§11); else batch
   long poll (§9.1).

A request with neither direction header therefore both uploads and
long-polls. This legacy combined form MUST NOT be used by new clients.

Routing on a resumable session is stricter (§14.8).

## 10. Stream frame format

Streamed legs (§11, §12) carry a sequence of frames inside the HTTP body:

```text
+--------+------------------------+-------------------+
| type   | length (uint32, BE)    | payload           |
| 1 byte | 4 bytes                | `length` bytes    |
+--------+------------------------+-------------------+
```

| Type | Name | Payload | Allowed on |
|---|---|---|---|
| `0x01` | Data | session bytes | non-resumable download, non-resumable upload, probe |
| `0x02` | Heartbeat | none (length 0) | all streamed legs |
| `0x03` | End | none (length 0) | all streamed legs |
| `0x04` | Gone | none (length 0) | downloads only |
| `0x05` | Ack | 8-byte BE uint64 offset | resumable legs (§14) |
| `0x06` | SeqData | 8-byte BE uint64 offset, then session bytes | resumable legs (§14) |

Rules:

1. Frame boundaries are independent of HTTP chunk or read boundaries. A
   decoder MUST NOT assume a frame arrives in one read.
2. Heartbeat, End and Gone frames MUST have length 0. Ack MUST have length 8.
3. Bounds on `length`: for Data, at most the direction's unit limit (§7.1);
   for SeqData, that limit plus 8. A decoder MUST reject a larger length
   before allocating for it, and treat it as a transport failure.
4. A sender SHOULD NOT send Data or SeqData frames with no session bytes. A
   receiver MUST ignore an empty Data frame.
5. **End** is a benign end of the leg: the session continues and the next
   leg should follow.
6. **Gone** means the session was closed server-side; the client MUST NOT
   open another leg for this session (equivalent to 410).
7. The body ending exactly at a frame boundary is equivalent to an End
   frame. The body ending inside a frame is a transport failure.
8. An unknown frame type, or a type not allowed on that leg, is a protocol
   error and ends the leg as a transport failure.

## 11. Streamed download

Negotiated by `poll_mode == "stream"`.

Request: `POST {prefix}/{id}/poll`, `X-Receive-Only: true`, empty body.

Server behaviour:

1. Responds **200** with `Content-Type: application/octet-stream` and
   `X-Accel-Buffering: no`, and **flushes the response headers immediately**,
   before any frame. (Clients bound the wait for response headers tightly,
   §17.)
2. Then loops:
   - waits up to `heartbeat_interval_ms` for downstream data (with the same
     coalescing as §9.1);
   - data → Data frame (≤ `poll_buffer_bytes` payload), flushed;
   - timeout → Heartbeat frame, flushed;
   - session closed → Gone frame, flushed, end of body;
   - after writing, if the leg has lasted `stream_max_duration_ms` or more →
     End frame, end of body.
3. Errors before the response starts use the status codes of §16 (for
   example 404, 410).

Client behaviour:

1. Keeps **at most one** download request (stream leg) in flight.
2. Decodes frames as they arrive and appends Data payloads to the downstream
   stream immediately.
3. Runs an **idle watchdog**: if no frame of any type arrives for
   `heartbeat_interval_ms` + grace (reference grace: 10 s), the leg is a
   transport failure.
4. On End (or clean EOF) opens the next leg immediately.
5. On Gone, treats the session as closed.

## 12. Streamed upload and the upload probe

Negotiated by `upload_stream_mode == "stream"`, then confirmed by the upload
probe unless the client is configured otherwise (§12.4).

### 12.1 Request

`POST {prefix}/{id}/poll`, `X-Send-Stream: true`, `Content-Type:
application/octet-stream`, body of unknown length (chunked or HTTP/2),
consisting of frames (§10).

### 12.2 Client (writer) behaviour

The client owns the leg lifecycle — it is the writer, so it is the only side
that knows when it is between frames.

1. Keeps **at most one** upload leg in flight.
2. Writes a Data frame (payload ≤ `max_send_bytes`, §20.1) whenever upstream
   data is available, coalescing as in §9.2.
3. Writes a Heartbeat frame whenever `heartbeat_interval_ms` passes with no
   data.
4. After writing a frame, if the leg has lasted `stream_max_duration_ms` or
   more, writes an End frame and ends the body (**rollover**), then opens the
   next leg immediately. A rollover is never performed mid-frame.
5. On shutdown, writes End and ends the body.
6. The server's response only arrives after the body ends. **200** means the
   leg ended cleanly. Anything else, or a connection error, is a transport
   failure.

### 12.3 Server (reader) behaviour

1. Reads frames and appends Data payloads to the upstream stream as each is
   decoded, without waiting for the body to end.
2. Runs a read-idle watchdog of `heartbeat_interval_ms` + 10 s; if it fires,
   the server abandons the request (the client sees a connection error).
3. Heartbeat: no action beyond resetting the watchdog.
4. End, or clean EOF at a frame boundary → **200**.
5. A frame that cannot be decoded (length bound exceeded, body ending
   mid-frame, read error or watchdog) → the server stops reading and ends
   the request. Frames decoded before it have been applied; the undecodable
   one is discarded. The response is unspecified: the server MAY answer any
   status or drop the connection (see §20.2). A conforming client never
   sends such a body, and MUST NOT take the response to mean that the bytes
   after the last complete frame were accepted.
6. A decoded frame of a type not allowed on the leg (for example Gone, or
   SeqData/Ack on a non-resumable session) → **400**.
7. Session closed → **410**.

### 12.4 Upload probe

Some proxies buffer a long-lived request body instead of forwarding it live.
Combined with yamux flow control this turns into a permanent hang rather than
an error, so a client that has not been told the path is safe SHOULD probe
once at connect time, before sending session data upstream:

1. Send `POST {prefix}/{id}/poll` with `X-Send-Stream: true` **and**
   `X-Send-Stream-Probe: true`.
2. Body: Data frames of filler (reference: 32 KiB each) totalling **at least
   266 240 bytes** (yamux window 262 144 + 4 096), followed by an End frame.
3. The probe passes iff a **200** arrives within the probe timeout
   (reference: 15 s).

The server handles a probe exactly like a real upload leg except that it
discards Data payloads; Data frames are allowed even on a resumable session,
and the probe does not take over the upstream direction (§14.6).

If the probe fails:

- **Non-resumable session:** the client uses batch upload (§9.2) on the same
  session for its whole life. The server accepts this.
- **Resumable session:** the session's upstream is immutably streamed, so the
  client MUST `DELETE` it and connect again with `prefer_stream_upload:
  false`, keeping `prefer_resume` only if the failed response had
  `batch_resume: true`.

A client configured to always stream uploads MAY skip the probe; one
configured never to stream uploads sends `prefer_stream_upload: false`.

## 13. WebSocket transport

Negotiated by `transport == "websocket"`.

### 13.1 Attach

`GET {prefix}/{id}/ws` as a WebSocket upgrade ([RFC 6455](https://www.rfc-editor.org/rfc/rfc6455)),
`http(s)` mapped to `ws(s)`. No subprotocol, no extensions (compression is
not negotiated). The `Origin` header is not checked. Credentials as in §4.

Errors before the upgrade: **404** unknown session; **400** session not
negotiated for WebSocket; **410** session closed; **409** a WebSocket is
already attached (non-resumable); **503** previous attachment still
detaching (resumable, retry).

The WebSocket is the session's sole transport: no poll requests are made.

### 13.2 Messages

Every protocol message is one **binary** WebSocket message:

```text
+--------+----------------------+
| type   | payload              |
| 1 byte | rest of the message  |
+--------+----------------------+
```

Types and payloads are those of §10, without the length field (the message
boundary is the length). Only Data (`0x01`), Heartbeat (`0x02`), Ack (`0x05`)
and SeqData (`0x06`) are used; End and Gone are never sent — the session
ending is signalled by closing the WebSocket.

- Text messages MUST be ignored. An empty binary message, or an unknown or
  disallowed type, is a protocol error and ends the WebSocket.
- Maximum message size: 1 + 8 + the direction's unit limit. The reference
  server accepts upstream messages up to `max_send_bytes + 9` bytes.
- Non-resumable sessions use Data and Heartbeat. Resumable sessions use
  SeqData, Ack and Heartbeat (§14).

### 13.3 Liveness and close

- Each side sends a Heartbeat whenever `heartbeat_interval_ms` passes without
  sending anything else.
- Each side treats `heartbeat_interval_ms` + grace without receiving any
  message as a transport failure (server grace: 10 s; reference client
  grace: 10 s).
- There is no rollover; `stream_max_duration_ms` does not apply.
- When the session ends server-side, the server closes with status 1000
  (normal closure). Otherwise it may drop the connection abruptly.
- The client treats any closure it did not initiate as a transport failure.
- Closing the WebSocket does **not** end the session; a client ending the
  session deliberately MUST also send `DELETE` (§15.1).

## 14. Resumable sessions

Negotiated by `resumable == true`. The session ID, server session and
everything above the transport (yamux and its streams) survive transport
failures for up to `resume_grace_ms` of detachment.

### 14.1 Byte model

Each direction is a byte stream numbered from offset 0. For the direction it
**sends**, each end keeps:

- `sendOffset`: one past the last byte taken from the application.
- `ackedOffset`: the peer has confirmed every byte below this.
- a **replay buffer** holding bytes `[ackedOffset, sendOffset)`.
- `sentCursor`: where the current transport is sending from,
  `ackedOffset ≤ sentCursor ≤ sendOffset`.

For the direction it **receives**, each end keeps `recvOffset`: the number of
bytes received contiguously and delivered to the application.

Sending never blocks on the peer: application writes are accepted
immediately. Acknowledgements only release replay memory.

### 14.2 Receiving data

A data unit carries an offset `off` and bytes `p` (SeqData frame, or a batch
body with `X-Send-Offset`). The receiver:

- `off > recvOffset` → **gap**: fatal. The session is no longer consistent.
- `off + len(p) ≤ recvOffset` → duplicate (a replay): discard.
- otherwise → deliver `p[recvOffset - off:]` and advance `recvOffset`.

### 14.3 Acknowledgements

An acknowledgement is a cumulative `recvOffset` value: "I have every byte
below this". The sender of the acknowledged direction:

- ack `n > sendOffset` → **bad ack**: fatal.
- `n ≤ ackedOffset` → ignore.
- otherwise → drop replay below `n`, set `ackedOffset = n`, and raise
  `sentCursor` to `n` if below.

Acks travel as Ack frames (streamed legs, WebSocket) or `X-Recv-Offset`
headers (batch). A lost ack is harmless because the next one is cumulative.

On streamed legs and WebSocket, an end:

- MUST precede its next data or heartbeat frame with an Ack frame whenever
  its `recvOffset` has changed since the last ack it sent;
- MUST, on every **new attachment** (new leg or new WebSocket), send an Ack
  before anything else if its `recvOffset` is non-zero, even if that value
  was already sent;
- SHOULD wake its sender to send an Ack early once 131 072 bytes (half a yamux
  window) have arrived unacknowledged. This is not needed for a received
  direction whose acks travel in batch headers.

### 14.4 Replay limit

Each end bounds its replay buffer per direction (reference: 16 MiB, local
configuration, not negotiated). If it overflows, the session becomes
**non-resumable for good**: it keeps working over its current transport,
stops retaining data, and its next transport failure ends it.

### 14.5 Resume handshake

After a transport failure the client stops all its legs (so nothing is
sending or receiving) and sends:

`POST {prefix}/{id}/resume` with body:

```json
{"protocol_version": 1, "recv_offset": <client's downstream recvOffset>}
```

The server:

1. 404 unknown session; 400 malformed; 426 wrong version; 409 not negotiated
   resumable; 410 closed or grace expired.
2. 409 if the session is already non-resumable (§14.4, §14.9).
3. 503 if another resume is in progress.
4. Detaches every current transport of the session and waits for it to stop
   (reference: up to 3 s; otherwise 503).
5. If `recv_offset` is outside `[ackedOffset, sendOffset]` of the downstream
   direction → marks the session non-resumable for good, **409**. (Letting a
   peer try other offsets could silently replay the wrong bytes.)
6. Otherwise drops replay below `recv_offset`, sets `ackedOffset =
   sentCursor = recv_offset`, and answers **200**:

```json
{"resumed": true, "recv_offset": <server's upstream recvOffset>}
```

The client then applies the same rule to the server's `recv_offset` against
its upstream state (outside the range → give up on the session), rewinds its
`sentCursor` to it, and attaches new legs. Both ends replay from the other's
offset before sending new data.

Client retry policy:

- `resumed` false or absent in a 200 → treat as 409.
- Any status below 500 → definitive; give up on the session.
- Network errors and 5xx (including 503) → retry with jittered exponential
  backoff (reference: start 250 ms, ×2, cap 2 s, ±20 % jitter) until
  `resume_grace_ms` has elapsed since the first attempt, then give up.
- For WebSocket, a successful handshake is followed by a new attach; if that
  fails, the next attempt repeats the handshake (it is idempotent).

Giving up means the session is lost: the client reports transport failure to
its caller, which typically connects a fresh session.

### 14.6 Attachment rules

- Each direction has **at most one** owner at a time on the server: a stream
  leg, a resumable batch request, or (for both directions) a WebSocket.
- A new request for a direction **displaces** the current owner: the server
  stops the old one and waits for it (reference: up to 3 s, otherwise 503 for
  the newcomer).
- During a resume handshake, attaches are refused with 503.
- The upload probe never takes ownership.

### 14.7 Resumable batch directions

Available only when `batch_resume == true` in the response. Bodies are raw
(not framed) and bounded exactly as in §9. Offsets are unsigned decimal
integers, sent even when zero. Each required header MUST appear exactly once;
missing, malformed or duplicated values → 400.

| Message | Required headers |
|---|---|
| batch upload request (`X-Send-Only`) | `X-Send-Offset`, `X-Recv-Offset` |
| batch download request (`X-Receive-Only`), empty body | `X-Recv-Offset` |
| batch download 200 response (non-empty body) | `X-Send-Offset`, `X-Recv-Offset`, `Content-Length` |
| batch download 204 response | `X-Recv-Offset` |
| batch upload 200 response (empty body) | `X-Recv-Offset` |

Here `X-Recv-Offset` on a request is the client's downstream `recvOffset`; on
a response it is the server's upstream `recvOffset`.

Server:

- A download request with a non-empty body → 400.
- Processes the request's `X-Recv-Offset` as an ack (§14.3).
- Upload: reads the **whole** body (bounded by `max_send_bytes`, else 413 and
  the session is closed) before accepting any of it (§14.2). A body that does
  not arrive completely is not delivered.
- Download: because batch downloads are serial, it **rewinds `sentCursor` to
  `ackedOffset`** at the start of each download request, so bytes from a
  response the client never received are resent.
- Download responses carry an explicit `Content-Length`.

Client:

- At most one batch download and one batch upload in flight.
- Reads and validates the **complete** response body before delivering it.
  A 200 with an empty body is malformed (transport failure).
- A download response is bounded by the poll deadline; one that starts but
  does not finish in time is a transport failure.
- Accepts an upload response's ack only after consuming its (empty) body.
- Never retransmits an upload blindly: after a failed upload request it
  performs the resume handshake first, so offsets decide what is resent.
- When downstream is streamed and upstream is batched, the client sends an
  **ack-only upload** — empty body — when its downstream ack is due.
  `X-Send-Offset` on such a request MUST NOT exceed the server's upstream
  `recvOffset`; the reference client sends `0`.

### 14.8 Request routing on a resumable session

1. `X-Send-Stream: true` → upload leg, only if the session negotiated streamed
   upload and not WebSocket; else 400.
2. WebSocket session, or not exactly one of `X-Send-Only` / `X-Receive-Only`
   → 400.
3. `X-Receive-Only` with `poll_mode == "stream"` → stream poll (§11), with
   SeqData/Ack frames.
4. `X-Receive-Only` with batch download, or `X-Send-Only` with batch upload,
   and `batch_resume` → §14.7.
5. Anything else → 400.

### 14.9 Frame rules on resumable legs

- Data frames (`0x01`) MUST NOT be sent on resumable legs (except the probe).
  Receiving one is a protocol error; the server additionally marks the
  session non-resumable.
- SeqData or Ack on a non-resumable leg is a protocol error.
- Any gap, bad ack or invalid frame makes the session non-resumable (client
  side: the client gives up on the session).

## 15. Session lifecycle

### 15.1 DELETE

`DELETE {prefix}/{id}` closes the session: **200**, or **404** if unknown. A
client ending a session deliberately SHOULD send DELETE (best-effort; the
reference bounds it to 5 s). Closing a transport, including a WebSocket,
does not end a session.

A resumable client MUST NOT send DELETE as part of resuming.

### 15.2 Non-resumable eviction

A non-resumable session with **nothing attached** whose last request started
more than `session_timeout_ms` ago is evicted. A session with a request
attached (for example a parked long poll) is never evicted. The sweep runs
periodically (reference: every 5 s), so eviction may lag slightly.

Applications MAY evict earlier (for example, the reference application
evicts a non-resumable session soon after its poll connection drops).

### 15.3 Resumable expiry

A resumable session is never evicted while something is attached. Once
detached, it expires `resume_grace_ms` later; after that **every** attach
(poll, upload, WebSocket, resume) is refused with 410 even if it has not been
swept yet.

Servers MAY cap the number of detached resumable sessions (reference: 1 024)
and evict the longest-detached first. A pure-batch resumable session only
counts once it has been detached for longer than its declared
`poll_interval_ms` (clamped to the grace) plus 10 s, because a healthy one has
nothing attached between polls.

### 15.4 Server close

The server may close a session at any time (shutdown, application decision,
§9.3). Parked requests then answer 410 or send Gone, and a WebSocket closes.
Subsequent requests receive **410** while the server still knows the session
ID, and **404** once it has forgotten it. Clients MUST treat 404 and 410 on
any session request as "this session is gone".

## 16. Status codes

### 16.1 Connect, poll, DELETE

| Status | Meaning | Client action |
|---|---|---|
| 200 | success | continue |
| 204 | batch long poll idle | poll again (§9.4); resumable: still process `X-Recv-Offset` |
| 400 | malformed request or wrong direction for the session | transport failure |
| 401 | authentication rejected | report; reconnecting later MAY succeed |
| 404 | unknown session | session gone |
| 409 | WebSocket already attached (non-resumable) | transport failure |
| 410 | session closed | session gone; do not treat as 204 |
| 413 | upload exceeded `max_send_bytes` | session gone; protocol violation |
| 426 | unsupported `protocol_version` | stop; do not retry |
| 500 | server failed to set up the session (connect) | retry later |
| 503 | previous attachment still detaching, or resume in progress | transient; resumable clients resume/retry |
| 3xx | typically an authentication redirect | not followed; report |

### 16.2 Resume

| Status | Meaning |
|---|---|
| 200 | resumed |
| 400 | malformed body |
| 404 | unknown session |
| 409 | not resumable, no longer resumable, or offset out of range — give up |
| 410 | session closed or grace expired |
| 426 | protocol version mismatch |
| 503 | transient — retry within grace |

### 16.3 WebSocket upgrade

See §13.1.

## 17. Timing constraints

Server-side, enforced at configuration time by the reference server:

- `session_timeout ≥ 2 × poll_timeout`.
- with streamed directions: `stream_max_duration ≥ 2 × heartbeat_interval`.
- `resume_grace ≤ 300 s`.

Client-side, the client MUST:

- keep `poll_timeout + poll_interval < session_timeout` (otherwise a healthy
  client between polls can be evicted); the reference client refuses to
  connect otherwise;
- for a resumable session with batch in both directions, keep
  `poll_interval < resume_grace`;
- send a Heartbeat on upload legs and WebSocket at least every
  `heartbeat_interval` (the server gives up after `heartbeat_interval` + 10 s);
- end upload legs at `stream_max_duration` (§12.2).

Client timeouts (reference values, RECOMMENDED):

| What | Bound |
|---|---|
| TCP/TLS dial | 10 s |
| connect, batch upload, resume, DELETE request | 15 s (DELETE: 5 s) |
| response headers, batch download | `poll_timeout` + 10 s |
| whole response, resumable batch download | dial + `poll_timeout` + 10 s |
| response headers, stream download | 10 s |
| response, upload leg | `stream_max_duration` + 10 s |
| idle watchdog, stream download and WebSocket | `heartbeat_interval` + 10 s |
| upload probe | 15 s |

Without such bounds, a silently black-holed connection is never detected.

## 18. Conformance levels

Because the server decides and every option falls back to batch, a client may
implement a subset and still interoperate with every server.

| Level | Client implements | Sends |
|---|---|---|
| L0 | connect, batch download, batch upload, DELETE | no `prefer_*` |
| L1 | L0 + streamed download | `prefer_stream_mode` |
| L2 | L1 + streamed upload and the probe | `prefer_stream_upload` |
| L3 | L0 + WebSocket | `prefer_websocket` |
| L4 | resumable sessions for every transport it implements, including §14.7 | `prefer_resume`, `batch_resume` |

A conforming server implements all levels it offers; the reference server
implements all of them.

## 19. Non-wire recommended client behaviour

These behaviours are not visible on the wire but are RECOMMENDED for clients
built on top of a pollmux connection.

- **Two distinct end conditions.** A client SHOULD distinguish "the transport
  failed" (back off before reconnecting) from "the layer above closed the
  connection while the transport was healthy" (reconnect promptly).
- **Reconnect backoff.** Reference: start 1 s, double up to 3 min; reset only
  after a connection has stayed up for 5 s; pause 500 ms after a peer-closed
  outcome.
- **Protocol version errors.** On 426, stop reconnecting.
- **Supersession.** A client that connects again while an older connection
  from the same client object is still running SHOULD retire the older one
  instead of letting both reconnect.
- **Resume stability.** A resumable client SHOULD give up on a session after
  5 consecutive successful resumes whose new legs failed within 2 s without
  moving any bytes, and after 3 consecutive batch download responses that
  timed out mid-body without delivering anything.

## 20. Known implementation notes

### 20.1 Upload unit size on streamed and WebSocket upload

The reference client sizes upload stream frames and upstream WebSocket
messages by `poll_buffer_bytes` rather than by `max_send_bytes`. With the
default limits (256 KiB vs 1 MiB) this is within `max_send_bytes`, as this
specification requires. A deployment configuring `poll_buffer_bytes >
max_send_bytes` would see the reference client exceed `max_send_bytes` on
those paths; new implementations MUST size upload units by
`max_send_bytes`.

### 20.2 Undecodable upload leg

When the reference server cannot decode a frame on an upload leg (§12.3
item 5), it stops reading without choosing a status, and Go's `net/http`
then answers **200** with an empty body if the connection is still usable.
A read error or watchdog expiry usually breaks the connection instead, and
the client sees a connection error. This is why §12.3 leaves the response
unspecified.
