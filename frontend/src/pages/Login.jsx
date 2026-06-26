import React from "react";
import { Navigate } from "react-router-dom";
import { Cube, GoogleLogo, Sparkle, Lightning } from "@phosphor-icons/react";
import { useAuth } from "../context/AuthContext";

export default function Login() {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <div className="h-screen w-screen flex items-center justify-center bg-[#09090B] text-[#71717A] font-mono text-xs">
        loading…
      </div>
    );
  }
  if (user) return <Navigate to="/dashboard" replace />;

  const handleSignIn = () => {
    // REMINDER: DO NOT HARDCODE THE URL, OR ADD ANY FALLBACKS OR REDIRECT URLS, THIS BREAKS THE AUTH
    const redirectUrl = window.location.origin + "/dashboard";
    window.location.href =
      "https://auth.emergentagent.com/?redirect=" + encodeURIComponent(redirectUrl);
  };

  return (
    <div
      data-testid="login-page"
      className="min-h-screen w-screen bg-[#09090B] text-[#FAFAFA] flex flex-col"
      style={{
        backgroundImage:
          "radial-gradient(circle at 18% 8%, rgba(71,140,191,0.10) 0%, transparent 38%), radial-gradient(circle at 84% 88%, rgba(0,229,255,0.07) 0%, transparent 45%)",
      }}
    >
      {/* Top bar */}
      <div className="h-12 border-b border-[#27272A] flex items-center px-6 shrink-0">
        <div className="flex items-center gap-2">
          <Cube size={18} weight="duotone" color="#478CBF" />
          <span className="font-mono text-xs tracking-tight">
            <span className="text-[#FAFAFA]">AI</span>
            <span className="text-[#478CBF]">·</span>
            <span className="text-[#A1A1AA]">GameForge</span>
          </span>
        </div>
        <div className="ml-auto font-mono text-[10px] uppercase tracking-widest text-[#52525B]">
          v1.0 · godot 4
        </div>
      </div>

      {/* Hero */}
      <div className="flex-1 grid grid-cols-1 lg:grid-cols-2 gap-0">
        {/* Left: copy + CTA */}
        <div className="flex flex-col justify-center px-10 lg:px-20 py-16 max-w-3xl">
          <div className="font-mono text-[10px] uppercase tracking-[0.3em] text-[#478CBF] mb-6 flex items-center gap-2">
            <span className="inline-block w-2 h-2 rounded-full bg-[#00E5FF]" />
            Prompt → 3D scene → Godot project
          </div>

          <h1 className="font-sans text-5xl lg:text-6xl leading-[1.05] tracking-tight mb-6">
            <span className="text-[#FAFAFA]">Forge 3D scenes</span>
            <br />
            <span className="text-[#71717A]">for Godot, in</span>{" "}
            <span
              className="text-[#FAFAFA]"
              style={{ borderBottom: "3px solid #478CBF" }}
            >
              one prompt
            </span>
            <span className="text-[#478CBF]">.</span>
          </h1>

          <p className="text-[#A1A1AA] text-base leading-relaxed mb-10 max-w-xl">
            Describe a game scene in plain English. Claude returns a strict
            scene spec. We render it instantly in a 3D viewport and let you
            download a working Godot&nbsp;4 project — no hallucinated{" "}
            <span className="font-mono text-[#38BDF8]">.tscn</span> files,
            ever.
          </p>

          <div className="flex flex-col sm:flex-row gap-3 mb-10">
            <button
              data-testid="google-signin-button"
              onClick={handleSignIn}
              className="bg-[#FAFAFA] hover:bg-[#E4E4E7] text-[#09090B] text-sm font-medium px-5 py-3 rounded-sm flex items-center justify-center gap-2 transition-colors"
            >
              <GoogleLogo size={16} weight="bold" />
              Continue with Google
            </button>
            <div className="text-[10px] uppercase tracking-widest font-mono text-[#52525B] flex items-center px-1">
              Free · No credit card
            </div>
          </div>

          <div className="grid grid-cols-3 gap-3 max-w-xl">
            {[
              { icon: Sparkle, title: "Deterministic", body: "JSON-to-.tscn pipeline, never raw text." },
              { icon: Lightning, title: "Instant Preview", body: "React Three Fiber renders as you prompt." },
              { icon: Cube, title: "Real Godot", body: "Export opens in Godot 4 with a single F5." },
            ].map(({ icon: Icon, title, body }, i) => (
              <div
                key={i}
                className="border border-[#27272A] bg-[#141414]/60 backdrop-blur-sm rounded-sm p-3"
              >
                <Icon size={14} color="#478CBF" weight="duotone" />
                <div className="font-mono text-[10px] uppercase tracking-wider mt-2 text-[#FAFAFA]">
                  {title}
                </div>
                <div className="text-[11px] text-[#71717A] leading-snug mt-1">
                  {body}
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Right: visual */}
        <div className="hidden lg:flex relative items-center justify-center border-l border-[#27272A] bg-[#0b0b0e] overflow-hidden">
          <div className="absolute inset-0 opacity-50"
            style={{
              backgroundImage:
                "linear-gradient(#1a1a1a 1px, transparent 1px), linear-gradient(90deg, #1a1a1a 1px, transparent 1px)",
              backgroundSize: "44px 44px",
              maskImage:
                "radial-gradient(ellipse at center, black 30%, transparent 75%)",
            }}
          />
          <div className="relative w-[480px] aspect-square">
            <div className="absolute inset-6 rounded-sm border border-[#27272A] bg-[#141414]/80 backdrop-blur-sm p-4 flex flex-col gap-2">
              <div className="text-[10px] font-mono uppercase tracking-widest text-[#52525B]">
                GameSceneSpec.json
              </div>
              <pre className="text-[11px] font-mono text-[#38BDF8] leading-relaxed overflow-hidden flex-1">
{`{
  "scene_name": "Main",
  "nodes": [
    { "kind": "StaticBody3D",
      "asset": "plane",
      "material": { "color": "#1f2933" } },
    { "kind": "CharacterBody3D",
      "asset": "capsule",
      "material": { "color": "#3498db" } },
    { "kind": "RigidBody3D",
      "asset": "cube",
      "material": { "color": "#e74c3c" } },
    { "kind": "DirectionalLight3D",
      "light_color": "#fff5e0" }
  ]
}`}
              </pre>
              <div className="border-t border-[#27272A] pt-2 flex items-center justify-between text-[10px] font-mono">
                <span className="text-[#71717A]">→</span>
                <span className="text-[#478CBF] uppercase tracking-widest">
                  Main.tscn
                </span>
              </div>
            </div>
            <div className="absolute -top-2 -right-2 px-2 py-1 bg-[#478CBF] text-[10px] uppercase tracking-widest font-mono text-white rounded-sm">
              v1.0
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
