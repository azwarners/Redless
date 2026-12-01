# Phase 5: Web research and temporal awareness

Install `pip install -e '.[mcp,research]'`.

The default agent appends static trust instructions to the system message
and prefixes the initial task message with a timestamp captured once when
the assignment starts, not when queued. Both messages remain stable during
subsequent inference calls and are recorded in the trajectory. This preserves
the static system prefix across assignments and avoids timestamp-driven cache
invalidation during an assignment. The timestamp is not a live clock; use
the authorized current-time tool for later time checks. Configure
`agent.timezone` in a standalone YAML profile, or set the top-level
`timezone` in the job gateway/worker JSON configuration (default UTC).

The separate research MCP service binds loopback only. Give it a randomly
generated bearer token (at least 32 characters) in REDLESS_RESEARCH_TOKEN,
shared only with the worker. Start with:

```sh
redless-research-mcp --timezone America/Phoenix --port 8766
```

Merge the following into the job configuration:

```json
{
  "timezone": "America/Phoenix",
  "external_tools": {
    "mcp_web_search": {
      "url": "http://127.0.0.1:8766/mcp",
      "remote_name": "search_web",
      "token_env": "REDLESS_RESEARCH_TOKEN",
      "timeout_seconds": 45,
      "max_output_chars": 18000
    },
    "mcp_current_time": {
      "url": "http://127.0.0.1:8766/mcp",
      "remote_name": "get_current_time",
      "token_env": "REDLESS_RESEARCH_TOKEN"
    }
  }
}
```

Authorize both aliases on the research profile. Clients must explicitly
select the tools. Keep native Bash and filesystem tools out of the research
profile unless required. Search is performed by DDGS with the DuckDuckGo
backend, without an API key. Provider availability, throttling, network
access, and dependency compatibility must be tested on the deployment VM.
Search queries are sent outside the local network; do not include secrets
or proprietary content. Search results include links, snippets and search
time, not verified publication dates or complete pages. The model should
cite links and distinguish evidence from inference. Arbitrary URL fetching
is deliberately not implemented in this increment: safe retrieval requires
SSRF, redirect, size, and content controls, preferably a dedicated fetch
service. The existing outgoing MCP interface can integrate such a service
later. Search output is untrusted and may contain prompt injection.

Tests use a mocked search backend and in-process FastMCP; live search and
HTTP authentication require acceptance testing.
