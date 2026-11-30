# Queue-backed Redless MCP (development)

Install in an existing Redless virtual environment using Python 3.10+:

```sh
pip install -e '.[mcp,dev]'
```

The MCP extra pins the initial HoogetzWutnext development commit and uses
FastMCP 2.x. Standalone Redless does not require these packages.

Create a private service-owned configuration file, for example
`/var/lib/redless/mcp.json`:

```json
{
  "database": "/var/lib/redless/mcp/jobs.db",
  "workspace_root": "/var/lib/redless/mcp/runs",
  "profiles": {
    "research": {
      "lane": "cpu",
      "model_profile": "slow_local.yaml",
      "allowed_tools": ["read_text"],
      "description": "Research without Bash"
    },
    "coding": {
      "lane": "cpu",
      "model_profile": "slow_local.yaml",
      "allowed_tools": ["bash", "read_text", "replace_text", "create_text"],
      "description": "Trusted coding"
    }
  },
  "clients": {"team": ["research", "coding"]}
}
```

Use the existing configured model profile. The worker creates a fresh empty
workspace per assignment; repository cloning, existing workspace selection,
web tools and outbound MCP are not part of this increment.

Run both processes under the unprivileged Redless service account, with the
existing model configuration environment. Use a private local directory and
restrict config and queue access. Example in separate terminals:

```sh
redless-worker --config /var/lib/redless/mcp.json --lane cpu --worker-id cpu-1
```

```sh
# Set REDLESS_MCP_TOKENS securely in the service environment, as a JSON map
# of high-entropy bearer token to client name (e.g. team). Do not log tokens.
redless-mcp --config /var/lib/redless/mcp.json
```

HTTP binds loopback by default. Configure Open WebUI's Streamable HTTP MCP
connection to the reachable /mcp endpoint with the configured bearer token.
Use an authenticated TLS reverse proxy or protected local tunnel for remote
connections. Do not expose raw HTTP on an untrusted network. For local stdio,
use redless-mcp --config ... --transport stdio --local-client team; operating
system access is the identity boundary for that mode.

Clients sharing a token identity share their jobs. Tool requests cannot
choose arbitrary model endpoints, filesystem paths or lanes. Both submission
and execution validate permissions. An empty allowed_tools list requests
no native tools. Bash grants unrestricted command execution as the worker
account; it is not a sandbox. Do not grant coding profiles to untrusted users.
Separate OS-level isolation is needed to protect queue/config files from
Bash-enabled workers. The initial service is for a trusted team only.
The worker does not need the MCP token environment variable.

## Testing

Run pytest tests/redless and the model regression tests before live inference.
Discover profiles, submit an empty-tool task, poll status, retrieve result,
submit two jobs on one lane and verify sequential execution. Cancel a queued
job and request cancellation of a running job. Disconnect and reconnect the
client. Verify another identity cannot read or cancel the first client's jobs.
Do not test with production repositories or credentials.

HoogetzWutnext intentionally blocks a lane after uncertain execution or worker
loss. Use its operator-only recovery API only after verifying local and remote
execution stopped; never blindly replay. A graceful worker shutdown waits for
the current job. List tasks searches the latest 1000 queue records; use known
task IDs to retrieve older results. No automatic retention or quotas yet.
