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

type Found = {
  headline: string;
  weather: object | null;
  weather_error: string | null;
  city_centre: [number, number];
  picks: Pick[];
};

/** The free weather service limits shared hosts, so the browser asks when the server cannot. */
async function load(): Promise<Found> {
  const found = await api<Found>("/api/suggestions");
  if (found.weather || !found.weather_error) return found;
  const [latitude, longitude] = found.city_centre;
  const url =
    "https://api.open-meteo.com/v1/forecast?current=temperature_2m,weather_code" +
    `&latitude=${latitude}&longitude=${longitude}`;
  try {
    const { current } = await (await fetch(url, { referrerPolicy: "no-referrer" })).json();
    const query = `temperature=${current.temperature_2m}&weather_code=${current.weather_code}`;
    return await api<Found>(`/api/suggestions?${query}`);
  } catch {
    return found; // suggestions by time of day are still useful
  }
}

/** Ideas for right now, chosen by the server from the time, the weather and your diet. */
export function Suggestions({ onPick }: { onPick: (text: string) => void }) {
  const [found, setFound] = useState<Found | null>(null);

  useEffect(() => {
    load().then(setFound, () => setFound(null));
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
