export type ToolCall = {
  id: string;
  name: string;
  summary: string;
  args: unknown;
  done?: { ok: boolean; summary: string; result: unknown };
};

/** One readable line per tool call, expandable to the raw JSON. */
export function ToolLine({ call }: { call: ToolCall }) {
  const icon = !call.done ? "…" : call.done.ok ? "✓" : "✕";
  return (
    <details className="text-sm text-muted" data-testid="tool-call">
      <summary className="cursor-pointer py-0.5">
        <span
          aria-hidden="true"
          className={`mr-2 font-bold ${call.done && !call.done.ok ? "text-bad" : "text-good"}`}
        >
          {icon}
        </span>
        {call.summary}
        {call.done && <span> → {call.done.summary}</span>}
      </summary>
      <pre className="my-1 max-h-60 overflow-auto rounded-xl bg-ink p-3 text-xs text-paper">
        {JSON.stringify(
          { tool: call.name, input: call.args, output: call.done?.result },
          null,
          2,
        )}
      </pre>
    </details>
  );
}
