# Phase 3.1: interrupting inference

The executor supplies its cancellation event to the direct llama.cpp adapter.
During SSE streaming, the reader checks that event on each received line and
closes the response on cancellation. Partial answers are not returned as
successful task results. Raw SSE bytes are decoded as UTF-8.

This implementation does not interrupt a blocked connection or read before
the next line arrives. Cancellation latency during prompt evaluation or a
stalled read is therefore limited by the configured HTTP timeout and server
behavior. LiteLLM and active native tools retain cooperative boundary checks.

Closing an HTTP connection does not prove that llama-server stopped. By default,
an interrupted request without a terminal response reports
inference_stop_unconfirmed; the queue worker maps this to uncertain, preserving
the occupied lane until an operator confirms stop. The existing machine result
contract represents this as a failed result with a structured error.

For a dedicated llama-server ONLY (one dispatcher, no external submissions,
no resumable streams), administrators can add the following to the model
section of the worker's YAML model profile:

```yaml
model:
  # existing settings unchanged
  cancel_verify_idle_timeout_seconds: 30
```

The server must expose authenticated GET /slots at the same origin, and the
configured API base must end in /v1. After closing a stream from which a model
chunk was received, Redless polls for a nonempty valid slot report with every
is_processing flag false. A timeout or unsupported response remains uncertain.
Do not enable the option if another dispatcher or a resumable stream can
submit work; the slots report is not a request-specific cancellation receipt.
The operator recovery procedure in HoogetzWutnext remains available.

Validate against the installed llama.cpp build before relying on automatic
lane release. Check actual server slot activity, not only the queue status.
Do not run a real cancellation test against production workloads.
