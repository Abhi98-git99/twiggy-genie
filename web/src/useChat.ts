/* The chat's state: the feed of messages, tool calls and trackers, the cart and the preview. */

import { useCallback, useEffect, useState } from "react";
import { api, streamChat, type Cart, type Order, type Preview } from "./api";
import type { ToolCall } from "./components/ToolLine";

export type Item =
  | { kind: "user" | "genie" | "error"; text: string }
  | { kind: "tool"; key: string; call: ToolCall }
  | { kind: "order"; order: Order };

export function useChat(onReply: (text: string) => void) {
  const [items, setItems] = useState<Item[]>([]);
  const [cart, setCart] = useState<Cart | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [options, setOptions] = useState<string[]>([]);
  const [conversation, setConversation] = useState<number | null>(null);
  const [busy, setBusy] = useState(true);

  const loadCart = useCallback(
    () => api<{ cart: Cart }>("/api/cart").then((r) => setCart(r.cart)),
    [],
  );

  useEffect(() => {
    Promise.all([
      api<any>("/api/conversations/latest"),
      api<Order[]>("/api/orders"),
      loadCart(),
    ])
      .then(([latest, orders]) => {
        const history: Item[] = latest.messages.map((m: any) => ({
          kind: m.role === "user" ? "user" : "genie",
          text: m.content,
        }));
        const active = orders.filter((o) => !["DELIVERED", "CANCELLED"].includes(o.status));
        setItems([...history, ...active.reverse().map((order) => ({ kind: "order", order }) as Item)]);
        setConversation(latest.conversation_id);
        setPreview(latest.preview);
      })
      .catch((e) => setItems([{ kind: "error", text: e.message }]))
      .finally(() => setBusy(false));
  }, [loadCart]);

  function handle(run: number, name: string, data: any) {
    if (name === "text_delta") {
      setItems((list) => {
        const last = list.at(-1);
        return last?.kind === "genie"
          ? [...list.slice(0, -1), { kind: "genie", text: last.text + data.text }]
          : [...list, { kind: "genie", text: data.text.trimStart() }];
      });
    } else if (name === "tool_start") {
      setItems((list) => [...list, { kind: "tool", key: `${run}-${data.id}`, call: data }]);
    } else if (name === "tool_end") {
      setItems((list) =>
        list.map((item) =>
          item.kind === "tool" && item.key === `${run}-${data.id}`
            ? { ...item, call: { ...item.call, done: data } }
            : item,
        ),
      );
    } else if (name === "cart") setCart(data);
    else if (name === "preview") setPreview(data);
    else if (name === "question") setOptions(data.options);
    else if (name === "order_status") setItems((list) => [...list, { kind: "order", order: data }]);
    else if (name === "error") setItems((list) => [...list, { kind: "error", text: data.message }]);
    else if (name === "done") {
      setConversation(data.conversation_id);
      if (!data.pending) setPreview(null);
      if (data.reply) onReply(data.reply);
    }
  }

  async function send(message: string, confirm = false) {
    if (busy || (!confirm && !message.trim())) return;
    const run = Date.now();
    setBusy(true);
    setOptions([]);
    setPreview(null);
    setItems((list) => [...list, { kind: "user", text: confirm ? "yes" : message }]);
    try {
      await streamChat({ message, confirm, conversation_id: conversation }, (name, data) =>
        handle(run, name, data),
      );
      await loadCart();
    } catch (e) {
      setItems((list) => [...list, { kind: "error", text: (e as Error).message }]);
    } finally {
      setBusy(false);
    }
  }

  function newChat() {
    setItems((list) => list.filter((item) => item.kind === "order"));
    setConversation(null);
    setPreview(null);
    setOptions([]);
  }

  return { items, cart, setCart, preview, setPreview, options, busy, send, newChat };
}
