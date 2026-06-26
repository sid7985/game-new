import React, { useEffect, useRef } from "react";
import { useNavigate } from "react-router-dom";
import { exchangeSession } from "../lib/api";
import { useAuth } from "../context/AuthContext";
import { Cube } from "@phosphor-icons/react";

/**
 * REMINDER: DO NOT HARDCODE THE URL, OR ADD ANY FALLBACKS OR REDIRECT URLS, THIS BREAKS THE AUTH
 *
 * This page is mounted whenever the URL fragment contains `session_id=...`.
 * It calls the backend to exchange that id for a real session_token cookie,
 * then navigates to the dashboard.
 */
export default function AuthCallback() {
  const navigate = useNavigate();
  const { setUser } = useAuth();
  const hasProcessed = useRef(false);

  useEffect(() => {
    if (hasProcessed.current) return;
    hasProcessed.current = true;

    const run = async () => {
      try {
        const hash = window.location.hash || "";
        const params = new URLSearchParams(hash.replace(/^#/, ""));
        const sid = params.get("session_id");
        if (!sid) {
          navigate("/login", { replace: true });
          return;
        }
        const user = await exchangeSession(sid);
        setUser(user);
        // Clean the URL and route to the dashboard.
        window.history.replaceState(null, "", "/dashboard");
        navigate("/dashboard", { replace: true, state: { user } });
      } catch (e) {
        console.error("Auth callback failed", e);
        navigate("/login", { replace: true });
      }
    };
    run();
  }, [navigate, setUser]);

  return (
    <div
      data-testid="auth-callback-loading"
      className="h-screen w-screen flex flex-col items-center justify-center bg-[#09090B] text-[#A1A1AA] gap-3"
    >
      <Cube size={28} weight="duotone" color="#478CBF" />
      <div className="font-mono text-xs uppercase tracking-widest text-[#71717A]">
        Establishing session…
      </div>
    </div>
  );
}
