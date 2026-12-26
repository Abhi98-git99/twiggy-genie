export type CartLine = {
  dish_id: string;
  name: string;
  unit_price: number;
  quantity: number;
  line_total: number;
};

export type Cart = {
  restaurant_name: string | null;
  items: CartLine[];
  total: number;
  eta_minutes: number | null;
  constraints: { diet: string; allergens: string[]; city: string; max_total: number | null };
  warnings: string[];
};

export type Preview = {
  cart: Cart;
  address: string;
  expires_at: string;
  requires_second_confirmation: boolean;
  second?: boolean;
};

export type Order = {
  order_id: number;
  status: string;
  restaurant_name: string;
  items: CartLine[];
  total: number;
  address: string;
  eta_minutes: number;
};

export type Profile = {
  diet: string;
  allergens: string[];
  city: string;
  address_line: string;
  lat?: number | null;
  lng?: number | null;
  default_budget: number | null;
};

export type Me = {
  email: string;
  profile: Profile | null;
  options: { cities: string[]; diets: string[]; allergens: string[] };
};

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function errorFrom(response: Response): Promise<ApiError> {
  const body = await response.json().catch(() => null);
  const detail = body?.detail;
  const message = Array.isArray(detail)
    ? detail.map((d) => `${d.loc?.at(-1)}: ${d.msg}`).join(". ")
    : (detail ?? "Something went wrong. Try again.");
  return new ApiError(response.status, message);
}

export async function api<T>(
  path: string,
  method = "GET",
  body?: unknown,
  extra: Record<string, string> = {},
): Promise<T> {
  const response = await fetch(path, {
    method,
    headers: body === undefined ? extra : { "Content-Type": "application/json", ...extra },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) throw await errorFrom(response);
  return response.json();
}

/** POST a chat message and call `onEvent` for every server-sent event in the answer. */
export async function streamChat(
  body: { message: string; conversation_id: number | null; confirm: boolean },
  onEvent: (name: string, data: any) => void,
): Promise<void> {
  const response = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok || !response.body) throw await errorFrom(response);
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    buffer += value;
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() ?? "";
    for (const block of blocks) {
      const name = block.match(/^event: (.*)$/m)?.[1];
      const data = block.match(/^data: (.*)$/m)?.[1];
      if (name && data) onEvent(name, JSON.parse(data));
    }
  }
}
