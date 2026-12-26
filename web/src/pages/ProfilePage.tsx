import { useState, type FormEvent } from "react";
import { api, type Me, type Profile } from "../api";
import { navigate } from "../App";

const DIET_LABELS: Record<string, string> = {
  jain: "Jain",
  veg: "Vegetarian",
  eggetarian: "Eggetarian",
  nonveg: "Non-vegetarian",
};

export function ProfilePage({ me, onSaved }: { me: Me; onSaved: () => Promise<void> }) {
  const [form, setForm] = useState<Profile>(
    me.profile ?? {
      diet: "veg",
      allergens: [],
      city: me.options.cities[0],
      address_line: "",
      default_budget: null,
    },
  );
  const [status, setStatus] = useState<{ ok: boolean; text: string } | null>(null);
  const update = (patch: Partial<Profile>) => setForm((f) => ({ ...f, ...patch }));

  async function submit(event: FormEvent) {
    event.preventDefault();
    try {
      // Without exact coordinates the server uses the city centre.
      const { lat: _lat, lng: _lng, ...body } = form;
      await api("/api/profile", "PUT", body);
      await onSaved();
      if (!me.profile) navigate("/");
      else setStatus({ ok: true, text: "Saved." });
    } catch (e) {
      setStatus({ ok: false, text: (e as Error).message });
    }
  }

  const toggle = (allergen: string) =>
    update({
      allergens: form.allergens.includes(allergen)
        ? form.allergens.filter((a) => a !== allergen)
        : [...form.allergens, allergen],
    });

  return (
    <main className="min-h-0 flex-1 overflow-y-auto py-6">
      <form onSubmit={submit} className="card mx-auto max-w-xl space-y-5">
        <div>
          <h1 className="text-2xl font-bold">Your profile</h1>
          <p className="text-sm text-muted">
            Genie and every connected assistant obey this. Only you can change it, here.
          </p>
        </div>
        <label className="block text-sm font-medium">
          City
          <select
            className="field mt-1"
            name="city"
            value={form.city}
            onChange={(e) => update({ city: e.target.value })}
          >
            {me.options.cities.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </label>
        <label className="block text-sm font-medium">
          Delivery address
          <input
            className="field mt-1"
            name="address_line"
            maxLength={200}
            placeholder={`City centre, ${form.city}`}
            value={form.address_line}
            onChange={(e) => update({ address_line: e.target.value })}
          />
        </label>
        <fieldset>
          <legend className="text-sm font-medium">Diet</legend>
          <div className="mt-2 flex flex-wrap gap-2">
            {me.options.diets.map((diet) => (
              <label key={diet} className="btn-quiet has-checked:border-brand has-checked:bg-brand has-checked:text-paper">
                <input
                  className="sr-only"
                  type="radio"
                  name="diet"
                  checked={form.diet === diet}
                  onChange={() => update({ diet })}
                />
                {DIET_LABELS[diet] ?? diet}
              </label>
            ))}
          </div>
        </fieldset>
        <fieldset>
          <legend className="text-sm font-medium">Allergies (never added to your cart)</legend>
          <div className="mt-2 flex flex-wrap gap-2">
            {me.options.allergens.map((allergen) => (
              <button
                type="button"
                key={allergen}
                aria-pressed={form.allergens.includes(allergen)}
                onClick={() => toggle(allergen)}
                className="btn-quiet aria-pressed:border-bad aria-pressed:bg-bad aria-pressed:text-paper"
              >
                {allergen.replace("_", " ")}
              </button>
            ))}
          </div>
        </fieldset>
        <label className="block text-sm font-medium">
          Usual budget per order, ₹ (optional, warns but does not block)
          <input
            className="field mt-1"
            type="number"
            name="default_budget"
            min={1}
            max={100000}
            value={form.default_budget ?? ""}
            onChange={(e) =>
              update({ default_budget: e.target.value ? Number(e.target.value) : null })
            }
          />
        </label>
        {status && (
          <p role="status" className={status.ok ? "text-good" : "text-bad"}>
            {status.text}
          </p>
        )}
        <button className="btn w-full">Save profile</button>
      </form>
    </main>
  );
}
