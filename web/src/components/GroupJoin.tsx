import { useState, type FormEvent } from "react";

const DIETS = [
  ["veg", "Vegetarian"],
  ["jain", "Jain"],
  ["eggetarian", "Eggetarian"],
  ["nonveg", "Non-vegetarian"],
];
const ALLERGENS = ["dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"];

/** A friend says who they are and what they cannot eat. No account needed. */
export function GroupJoin({
  onJoin,
}: {
  onJoin: (body: { name: string; diet: string; allergens: string[] }) => void;
}) {
  const [name, setName] = useState("");
  const [diet, setDiet] = useState("veg");
  const [allergens, setAllergens] = useState<string[]>([]);

  function submit(event: FormEvent) {
    event.preventDefault();
    onJoin({ name, diet, allergens });
  }

  return (
    <form onSubmit={submit} className="card space-y-4">
      <label className="block text-sm font-medium">
        Your name
        <input
          className="field mt-1"
          required
          maxLength={30}
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
      </label>
      <label className="block text-sm font-medium">
        Your diet
        <select className="field mt-1" value={diet} onChange={(e) => setDiet(e.target.value)}>
          {DIETS.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <fieldset>
        <legend className="text-sm font-medium">Your allergies</legend>
        <div className="mt-2 flex flex-wrap gap-2">
          {ALLERGENS.map((a) => (
            <button
              type="button"
              key={a}
              aria-pressed={allergens.includes(a)}
              className="btn-quiet aria-pressed:border-bad aria-pressed:bg-bad aria-pressed:text-paper"
              onClick={() =>
                setAllergens((now) =>
                  now.includes(a) ? now.filter((x) => x !== a) : [...now, a],
                )
              }
            >
              {a.replace("_", " ")}
            </button>
          ))}
        </div>
      </fieldset>
      <button className="btn w-full" disabled={!name.trim()}>
        Join the order
      </button>
    </form>
  );
}
