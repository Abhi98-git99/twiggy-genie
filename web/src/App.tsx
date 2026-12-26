import { useCallback, useEffect, useState } from "react";
import { api, ApiError, type Me } from "./api";
import { AuthPage } from "./pages/AuthPage";
import { ChatPage } from "./pages/ChatPage";
import { ConnectPage } from "./pages/ConnectPage";
import { GroupPage } from "./pages/GroupPage";
import { GroupStartPage } from "./pages/GroupStartPage";
import { ProfilePage } from "./pages/ProfilePage";

export function navigate(path: string) {
  window.history.pushState({}, "", path);
  window.dispatchEvent(new PopStateEvent("popstate"));
}

const LINKS = [
  ["/", "Chat"],
  ["/group", "Group order"],
  ["/profile", "Profile"],
  ["/connect", "Connect your assistant"],
] as const;

export function App() {
  const [path, setPath] = useState(window.location.pathname);
  const [me, setMe] = useState<Me | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "signed-out" | "error">("loading");

  const refresh = useCallback(async () => {
    try {
      setMe(await api<Me>("/api/me"));
      setState("ready");
    } catch (error) {
      setState(error instanceof ApiError && error.status === 401 ? "signed-out" : "error");
    }
  }, []);

  useEffect(() => {
    const onPop = () => setPath(window.location.pathname);
    window.addEventListener("popstate", onPop);
    refresh();
    return () => window.removeEventListener("popstate", onPop);
  }, [refresh]);

  if (state === "loading")
    return <p className="p-8 text-center text-muted">Waking up the kitchen…</p>;
  if (state === "error")
    return (
      <div className="p-8 text-center">
        <p className="mb-4">Twiggy could not be reached.</p>
        <button className="btn" onClick={refresh}>
          Try again
        </button>
      </div>
    );
  const invite = path.match(/^\/group\/([\w-]+)$/)?.[1];
  if (invite && (state === "signed-out" || !me?.profile))
    return (
      <div className="mx-auto flex h-dvh max-w-3xl flex-col px-3 sm:px-6">
        <header className="border-b border-line py-2 font-display text-xl font-bold text-brand">
          Twiggy <em className="text-accent">Genie</em>
        </header>
        <GroupPage code={invite} />
      </div>
    );
  if (state === "signed-out" || !me)
    return <AuthPage mode={path === "/signup" ? "signup" : "login"} onDone={refresh} />;

  const page = !me.profile ? "/profile" : path;
  const logout = async () => {
    await api("/api/auth/logout", "POST");
    navigate("/login");
    setState("signed-out");
  };

  return (
    <div className="mx-auto flex h-dvh max-w-6xl flex-col px-3 sm:px-6">
      <header className="flex flex-wrap items-center gap-x-4 gap-y-1 border-b border-line py-2">
        <span className="font-display text-xl font-bold text-brand">
          Twiggy <em className="text-accent">Genie</em>
        </span>
        <nav aria-label="Main" className="order-3 flex w-full flex-wrap gap-1 sm:order-none sm:w-auto">
          {LINKS.map(([href, label]) => (
            <a
              key={href}
              href={href}
              aria-current={page === href ? "page" : undefined}
              onClick={(e) => {
                e.preventDefault();
                navigate(href);
              }}
              className={`whitespace-nowrap rounded-full px-3 py-1.5 text-sm font-medium ${
                page === href ? "bg-brand text-paper" : "text-muted hover:text-ink"
              }`}
            >
              {label}
            </a>
          ))}
        </nav>
        <button className="btn-quiet ml-auto" onClick={logout}>
          Log out
        </button>
      </header>
      {page === "/profile" ? (
        <ProfilePage me={me} onSaved={refresh} />
      ) : page === "/connect" ? (
        <ConnectPage />
      ) : invite ? (
        <GroupPage key={invite} code={invite} />
      ) : page === "/group" ? (
        <GroupStartPage />
      ) : (
        <ChatPage city={me.profile!.city} />
      )}
    </div>
  );
}
