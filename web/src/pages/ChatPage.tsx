import { useEffect, useRef, useState, type FormEvent } from "react";
import { CartPanel } from "../components/CartPanel";
import { OrderTracker } from "../components/OrderTracker";
import { PreviewCard } from "../components/PreviewCard";
import { Suggestions } from "../components/Suggestions";
import { ToolLine } from "../components/ToolLine";
import { useChat, type Item } from "../useChat";
import { canListen, canSpeak, listen, speak } from "../voice";

const IDEAS = [
  "Something spicy under ₹300 within 30 minutes",
  "A light lunch",
  "Kuch meetha 200 ke andar",
];

function Entry({ item }: { item: Item }) {
  if (item.kind === "tool") return <ToolLine call={item.call} />;
  if (item.kind === "order") return <OrderTracker initial={item.order} />;
  if (item.kind === "error")
    return (
      <p role="alert" className="rounded-2xl border border-bad px-4 py-2 text-bad">
        {item.text}
      </p>
    );
  const mine = item.kind === "user";
  return (
    <p
      data-testid={mine ? "user-message" : "genie-message"}
      className={`max-w-[85%] whitespace-pre-wrap rounded-2xl px-4 py-2 ${
        mine ? "ml-auto bg-brand text-paper" : "border border-line bg-card"
      }`}
    >
      {item.text}
    </p>
  );
}

export function ChatPage({ city }: { city: string }) {
  const [readAloud, setReadAloud] = useState(false);
  const chat = useChat((reply) => readAloud && speak(reply));
  const [draft, setDraft] = useState("");
  const [sheet, setSheet] = useState(false);
  const [stopListening, setStopListening] = useState<(() => void) | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const end = useRef<HTMLDivElement>(null);

  // Braces matter: newer browsers return a promise here, and React would call it as a cleanup.
  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [chat.items, chat.preview]);

  function submit(event: FormEvent) {
    event.preventDefault();
    chat.send(draft);
    setDraft("");
  }

  function mic() {
    if (stopListening) return stopListening();
    const stop = listen(setDraft, () => {
      setStopListening(null);
      input.current?.focus();
    });
    setStopListening(() => stop);
  }

  const panel = (
    <CartPanel cart={chat.cart} onCart={chat.setCart} onCleared={() => chat.setPreview(null)} />
  );
  const count = chat.cart?.items.reduce((sum, i) => sum + i.quantity, 0) ?? 0;

  return (
    <div className="flex min-h-0 flex-1 gap-6">
      <main className="flex min-w-0 flex-1 flex-col">
        <div className="flex items-center justify-between gap-2 py-2 text-sm text-muted">
          <span>Delivering in {city}</span>
          <span className="flex gap-2">
            {canSpeak && (
              <button
                className="btn-quiet aria-pressed:bg-accent/30"
                aria-pressed={readAloud}
                onClick={() => {
                  if (readAloud) window.speechSynthesis.cancel();
                  setReadAloud(!readAloud);
                }}
              >
                Read aloud
              </button>
            )}
            <button className="btn-quiet" onClick={chat.newChat} disabled={chat.busy}>
              New chat
            </button>
          </span>
        </div>

        <div className="min-h-0 flex-1 space-y-2 overflow-y-auto pb-3" role="log" aria-label="Chat">
          {chat.items.length === 0 && !chat.busy && (
            <div className="py-10 text-center">
              <h1 className="text-3xl font-bold text-brand">What are you hungry for?</h1>
              <p className="mt-1 text-muted">English or Hinglish. Genie never orders without your yes.</p>
              <div className="mt-4 flex flex-wrap justify-center gap-2">
                {IDEAS.map((idea) => (
                  <button key={idea} className="btn-quiet" onClick={() => chat.send(idea)}>
                    {idea}
                  </button>
                ))}
              </div>
              <Suggestions onPick={chat.send} />
            </div>
          )}
          {chat.items.map((item, index) => (
            <Entry key={item.kind === "order" ? `order-${item.order.order_id}` : index} item={item} />
          ))}
          {chat.preview && (
            <PreviewCard
              preview={chat.preview}
              busy={chat.busy}
              onConfirm={() => chat.send("", true)}
              onChange={() => input.current?.focus()}
            />
          )}
          {chat.options.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {chat.options.map((option) => (
                <button key={option} className="btn-quiet" onClick={() => chat.send(option)}>
                  {option}
                </button>
              ))}
            </div>
          )}
          {chat.busy && (
            <p className="animate-pulse text-sm text-muted" role="status">
              Genie is working…
            </p>
          )}
          <div ref={end} />
        </div>

        <button
          className="btn-quiet mb-2 justify-between lg:hidden"
          aria-expanded={sheet}
          onClick={() => setSheet(!sheet)}
        >
          <span>Cart ({count})</span>
          <span>₹{chat.cart?.total ?? 0}</span>
        </button>

        <form onSubmit={submit} className="flex gap-2 pb-3">
          <input
            ref={input}
            className="field"
            aria-label="Message Genie"
            placeholder={stopListening ? "Listening…" : "What would you like?"}
            maxLength={500}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
          />
          {canListen && (
            <button
              type="button"
              className="btn-quiet shrink-0 aria-pressed:bg-bad aria-pressed:text-paper"
              aria-label="Speak your order"
              aria-pressed={Boolean(stopListening)}
              onClick={mic}
            >
              🎤
            </button>
          )}
          <button className="btn shrink-0" disabled={chat.busy || !draft.trim()}>
            Send
          </button>
        </form>
      </main>

      <aside className="hidden w-80 shrink-0 overflow-y-auto py-3 lg:block">
        <div className="card">{panel}</div>
      </aside>
      {sheet && (
        <div className="fixed inset-0 z-10 flex items-end bg-ink/40 lg:hidden" onClick={() => setSheet(false)}>
          <div
            role="dialog"
            aria-label="Cart"
            className="max-h-[75dvh] w-full overflow-y-auto rounded-t-3xl bg-card p-5"
            onClick={(e) => e.stopPropagation()}
          >
            {panel}
            <button className="btn mt-4 w-full" onClick={() => setSheet(false)}>
              Back to chat
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
