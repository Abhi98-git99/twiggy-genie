import { useEffect, useState } from "react";
import { api } from "../api";

type Token = { id: number; label: string; expires_at: string };

function configs(url: string, token: string) {
  const auth = `Bearer ${token}`;
  return [
    {
      name: "Cursor (~/.cursor/mcp.json)",
      text: JSON.stringify({ mcpServers: { twiggy: { url, headers: { Authorization: auth } } } }, null, 2),
    },
    {
      name: "Claude Desktop (claude_desktop_config.json)",
      text: JSON.stringify(
        {
          mcpServers: {
            twiggy: {
              command: "npx",
              args: ["-y", "mcp-remote", url, "--header", "Authorization:${TWIGGY_AUTH}"],
              env: { TWIGGY_AUTH: auth },
            },
          },
        },
        null,
        2,
      ),
    },
    {
      name: "MCP Inspector",
      text: `npx @modelcontextprotocol/inspector --cli ${url} --transport http --header "Authorization: ${auth}" --method tools/list`,
    },
  ];
}

export function ConnectPage() {
  const [tokens, setTokens] = useState<Token[] | null>(null);
  const [fresh, setFresh] = useState<{ token: string; mcp_url: string } | null>(null);
  const [label, setLabel] = useState("My assistant");
  const [error, setError] = useState("");

  const load = () =>
    api<Token[]>("/api/tokens")
      .then(setTokens)
      .catch((e) => setError(e.message));
  useEffect(() => void load(), []);

  async function create() {
    setError("");
    try {
      setFresh(await api("/api/tokens", "POST", { label }));
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function revoke(id: number) {
    await api(`/api/tokens/${id}`, "DELETE").catch((e) => setError(e.message));
    await load();
  }

  return (
    <main className="min-h-0 flex-1 overflow-y-auto py-6">
      <div className="mx-auto max-w-2xl space-y-4">
        <div className="card space-y-3">
          <h1 className="text-2xl font-bold">Connect your assistant</h1>
          <p className="text-sm text-muted">
            Order from Claude, Cursor or any MCP client. A token acts as you for 30 days; it cannot
            change your profile or allergies.
          </p>
          <div className="flex flex-col gap-2 sm:flex-row">
            <input
              className="field"
              aria-label="Token name"
              maxLength={60}
              value={label}
              onChange={(e) => setLabel(e.target.value)}
            />
            <button className="btn shrink-0" onClick={create} disabled={!label.trim()}>
              Create token
            </button>
          </div>
          {error && <p className="text-bad">{error}</p>}
        </div>

        {fresh && (
          <div className="card space-y-3" data-testid="new-token">
            <p className="font-semibold">Copy this now. It is shown only once.</p>
            {configs(fresh.mcp_url, fresh.token).map((config) => (
              <div key={config.name}>
                <div className="flex items-center justify-between gap-2">
                  <h2 className="font-bold">{config.name}</h2>
                  <button
                    className="btn-quiet"
                    onClick={() => navigator.clipboard.writeText(config.text)}
                  >
                    Copy
                  </button>
                </div>
                <pre className="mt-1 overflow-x-auto rounded-xl bg-ink p-3 text-xs text-paper">
                  {config.text}
                </pre>
              </div>
            ))}
          </div>
        )}

        <div className="card">
          <h2 className="font-bold">Active tokens</h2>
          {tokens === null ? (
            <p className="text-muted">Loading…</p>
          ) : tokens.length === 0 ? (
            <p className="text-muted">None yet.</p>
          ) : (
            <ul className="divide-y divide-line">
              {tokens.map((t) => (
                <li key={t.id} className="flex items-center justify-between gap-2 py-2">
                  <span>
                    {t.label}
                    <span className="block text-xs text-muted">
                      expires {new Date(t.expires_at).toLocaleDateString()}
                    </span>
                  </span>
                  <button className="btn-quiet" onClick={() => revoke(t.id)}>
                    Revoke
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </main>
  );
}
