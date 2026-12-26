import { useEffect, useState } from "react";
import { api } from "../api";

type Pick = {
  dish_id: string;
  name: string;
  price: number;
  restaurant_name: string;
  eta_minutes: number;
  order_text: string;
};

type Found = { headline: string; weather: object | null; picks: Pick[] };

/** Ideas for right now, chosen by the server from the time, the weather and your diet. */
export function Suggestions({ onPick }: { onPick: (text: string) => void }) {
  const [found, setFound] = useState<Found | null>(null);

  useEffect(() => {
    api<Found>("/api/suggestions").then(setFound, () => setFound(null));
  }, []);

  if (!found || found.picks.length === 0) return null;
  return (
    <section aria-label="Suggestions" className="card mx-auto mt-5 max-w-md text-left">
      <p className="text-sm font-semibold">{found.headline}</p>
      <ul className="mt-2 space-y-2">
        {found.picks.map((p) => (
          <li key={p.dish_id}>
            <button
              className="w-full rounded-xl border border-line px-3 py-2 text-left hover:border-brand"
              onClick={() => onPick(p.order_text)}
            >
              <span className="font-medium">{p.name}</span>
              <span className="block text-xs text-muted">
                {p.restaurant_name} · ₹{p.price} · about {p.eta_minutes} min
              </span>
            </button>
          </li>
        ))}
      </ul>
      {found.weather && (
        <p className="mt-2 text-xs text-muted">
          <a href="https://open-meteo.com/" target="_blank" rel="noreferrer" className="underline">
            Weather data by Open-Meteo.com
          </a>
        </p>
      )}
    </section>
  );
}
