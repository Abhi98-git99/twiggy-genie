import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import { navigate } from "../App";

type Place = {
  restaurant_id: string;
  name: string;
  cuisine: string;
  rating: number;
  is_open: boolean;
  eta_minutes: number;
};

/** The host picks a restaurant; everyone then orders from its menu. */
export function GroupStartPage() {
  const [query, setQuery] = useState("");
  const [places, setPlaces] = useState<Place[]>([]);
  const [message, setMessage] = useState("");

  async function search(text: string) {
    try {
      const found = await api<{ restaurants: Place[]; message: string }>(
        `/api/search?limit=10&query=${encodeURIComponent(text)}`,
      );
      setPlaces(found.restaurants);
      setMessage(found.restaurants.length ? "" : found.message);
    } catch (error) {
      setMessage((error as Error).message);
    }
  }

  useEffect(() => {
    search("");
  }, []);

  async function start(restaurant_id: string) {
    try {
      const { code } = await api<{ code: string }>("/api/groups", "POST", { restaurant_id });
      navigate(`/group/${code}`);
    } catch (error) {
      setMessage((error as Error).message);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    search(query);
  }

  return (
    <main className="min-h-0 flex-1 overflow-y-auto py-6">
      <div className="mx-auto max-w-xl space-y-4">
        <div>
          <h1 className="text-2xl font-bold">Group order</h1>
          <p className="text-sm text-muted">
            Pick a place, share the link, and friends add their own dishes. You place the order.
          </p>
        </div>
        <form onSubmit={submit} className="flex gap-2">
          <input
            className="field"
            aria-label="Search restaurants"
            placeholder="Dish or restaurant"
            maxLength={100}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <button className="btn shrink-0">Search</button>
        </form>
        {message && <p role="status">{message}</p>}
        <ul className="space-y-2">
          {places.map((place) => (
            <li key={place.restaurant_id} className="card flex items-center justify-between gap-3">
              <span>
                <span className="font-semibold">{place.name}</span>
                <span className="block text-xs text-muted">
                  {place.cuisine} · rated {place.rating} · about {place.eta_minutes} min
                </span>
              </span>
              <button className="btn-quiet" onClick={() => start(place.restaurant_id)}>
                Start
              </button>
            </li>
          ))}
        </ul>
      </div>
    </main>
  );
}
