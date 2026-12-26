import { api, type Order } from "./api";

export type Line = { dish_id: string; name: string; quantity: number; line_total: number };

export type Group = {
  restaurant_name: string;
  status: "OPEN" | "PLACED";
  expired: boolean;
  joined: boolean;
  is_host: boolean;
  members: { name: string; you: boolean; items: Line[] }[];
  total: number;
  order: Order | null;
};

export type Dish = {
  dish_id: string;
  name: string;
  price: number;
  veg_type: string;
  allergens: string[];
  blocked_reasons: string[];
};

/** Calls for one group. A friend is recognised by the key kept in this browser. */
export function groupApi(code: string) {
  const base = `/api/groups/${encodeURIComponent(code)}`;
  const storage = `group-${code}`;
  const headers = (): Record<string, string> => {
    const key = localStorage.getItem(storage);
    return key ? { "X-Member-Key": key } : {};
  };
  return {
    view: () => api<Group>(base, "GET", undefined, headers()),
    menu: () => api<Dish[]>(`${base}/menu`, "GET", undefined, headers()),
    async join(body: { name: string; diet: string; allergens: string[] }) {
      const { member_key } = await api<{ member_key: string }>(`${base}/join`, "POST", body);
      localStorage.setItem(storage, member_key);
    },
    setItem: (dishId: string, quantity: number) =>
      api<Group>(`${base}/items/${dishId}`, "PUT", { quantity }, headers()),
    preview: () =>
      api<{
        confirmation_id: string;
        total: number;
        address: string;
        eta_minutes: number;
        requires_second_confirmation: boolean;
        warnings: string[];
      }>(`${base}/preview`, "POST"),
    place: (confirmation_id: string) =>
      api<{ placed: boolean; confirmation_id?: string; total: number }>(`${base}/place`, "POST", {
        confirmation_id,
      }),
  };
}
