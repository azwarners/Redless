# Outbound MCP tools (Phase 4)

Install the mcp extra for the queue worker or mcp-client for programmatic
executor integration. The administrator configures individual named tools
in the job API JSON configuration:

```json
"external_tools": {
  "mcp_search": {
    "url": "http://127.0.0.1:8766/mcp",
    "remote_name": "search",
    "token_env": "SEARCH_MCP_TOKEN",
    "timeout_seconds": 30,
    "max_output_chars": 12000
  }
}
```

Add the alias to the desired profile's allowed_tools. The submitting client
must explicitly request that alias. Existing native-only configurations and
empty tool lists remain valid. The worker rechecks the current configuration.
Aliases start with mcp_ and cannot collide with native tools. The actual
schema is discovered from the approved server at task start. Only selected
tools are advertised and dispatch checks the same allowlist. The model
cannot choose URLs, credentials, remote tool names or transport settings.

The worker reads credentials from its environment. Do not provide gateway
bearer tokens to the worker. Use trusted MCP servers and encrypted transport
for remote endpoints. Remote outputs are untrusted data, not instructions.
Only text and structured output are returned, with bounded model observations.
Remote tools may perform side effects: do not enable write tools for
untrusted tasks. No automatic retry is performed. A timed-out remote call
may still be executing; do not assume it was rolled back. Cancellation is
checked at tool boundaries, not remotely confirmed. For this initial
increment use read-only, bounded remote tools only. Bash remains a separate
capability and is not a sandbox.

This implementation uses the existing OpenAI native tool protocol in the
llama.cpp and LiteLLM adapters. External tools are disabled for assessment
mode. Standalone machine CLI and human CLI have no outbound catalog by
default; programmatic RedlessExecutor accepts an administrator catalog.
The queue worker is the initial configured entry point. HTTP transport only,
no arbitrary stdio subprocesses. Phase 5 will supply web and time capabilities.
