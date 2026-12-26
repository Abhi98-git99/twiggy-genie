import { useState, type FormEvent } from "react";
import { api } from "../api";
import { navigate } from "../App";

export function AuthPage({ mode, onDone }: { mode: "login" | "signup"; onDone: () => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const signup = mode === "signup";

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api(`/api/auth/${mode}`, "POST", { email, password });
      navigate(signup ? "/profile" : "/");
      onDone();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-dvh max-w-sm flex-col justify-center px-4 py-8">
      <h1 className="text-4xl font-bold text-brand">
        Twiggy <em className="text-accent">Genie</em>
      </h1>
      <p className="mt-2 text-muted">
        Say what you feel like eating. Genie finds it, keeps your allergies out, and waits for your
        yes.
      </p>
      <form onSubmit={submit} className="card mt-6 space-y-3">
        <h2 className="text-xl font-bold">{signup ? "Create your account" : "Welcome back"}</h2>
        <label className="block text-sm font-medium">
          Email
          <input
            className="field mt-1"
            type="email"
            name="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </label>
        <label className="block text-sm font-medium">
          Password
          <input
            className="field mt-1"
            type="password"
            name="password"
            autoComplete={signup ? "new-password" : "current-password"}
            required
            minLength={8}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
          {signup && <span className="font-normal text-muted">At least 8 characters.</span>}
        </label>
        {error && (
          <p role="alert" className="text-sm text-bad">
            {error}
          </p>
        )}
        <button className="btn w-full" disabled={busy}>
          {busy ? "One moment…" : signup ? "Sign up" : "Log in"}
        </button>
      </form>
      <button
        className="mt-4 text-sm underline"
        onClick={() => {
          setError("");
          navigate(signup ? "/login" : "/signup");
        }}
      >
        {signup ? "I already have an account" : "New here? Create an account"}
      </button>
    </main>
  );
}
