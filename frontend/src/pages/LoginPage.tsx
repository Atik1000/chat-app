import { useState, type FormEvent } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";

export function LoginPage() {
  const { user, loading, login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  if (!loading && user) {
    return <Navigate to="/" replace />;
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await login(email.trim(), password);
      navigate("/", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid email or password.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="grid min-h-screen lg:grid-cols-12 bg-[var(--color-canvas)]">
      {/* Editorial botanical panel */}
      <div className="relative hidden lg:col-span-6 lg:flex flex-col justify-between bg-[var(--color-brand)] p-12 text-white overflow-hidden">
        <div
          className="absolute inset-0 opacity-45 bg-cover bg-center"
          style={{ backgroundImage: "url('/static/villa_pictures/a1.webp')" }}
          aria-hidden="true"
        />
        <div
          className="absolute inset-0 bg-gradient-to-t from-[var(--color-brand)]/90 via-[var(--color-brand)]/55 to-[var(--color-brand)]/65"
          aria-hidden="true"
        />
        <div className="relative z-10 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-white/15 font-display text-xl font-medium backdrop-blur-sm">
            D
          </div>
          <span className="font-display text-2xl font-medium">Dawa Village</span>
        </div>

        <div className="relative z-10 max-w-md space-y-4">
          <h1 className="font-display text-4xl font-normal leading-tight">
            Villa operations and WhatsApp booking concierge in one place.
          </h1>
          <p className="text-sm leading-relaxed text-white/80">
            Manage suites, toggle availability between open and paused, oversee guest bookings,
            and keep the AI concierge synchronized with your latest villa details.
          </p>
        </div>

        <div className="relative z-10 text-xs text-white/65">
          Komamboga Rd, Kampala, Uganda · Africa/Kampala
        </div>
      </div>

      {/* Sign in form */}
      <div className="flex items-center justify-center p-6 lg:col-span-6">
        <div className="w-full max-w-sm">
          <div className="mb-8">
            <div className="mb-4 flex h-10 w-10 items-center justify-center rounded-lg bg-[var(--color-brand)] font-display text-xl font-medium text-white lg:hidden">
              D
            </div>
            <h1 className="font-display text-3xl font-medium text-[var(--color-ink)]">Sign in</h1>
            <p className="mt-2 text-sm text-[var(--color-ink-muted)]">
              Enter your owner or admin credentials to open the dashboard.
            </p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            {error && (
              <div className="rounded-lg bg-[var(--color-danger-soft)] px-4 py-3 text-sm text-[var(--color-danger)]">
                {error}
              </div>
            )}

            <div>
              <label htmlFor="login-email" className="block text-sm font-medium text-[var(--color-ink)]">
                Email address
              </label>
              <input
                id="login-email"
                name="email"
                type="email"
                autoComplete="email"
                required
                autoFocus
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="owner@dawavillage.com"
                className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2.5 text-sm text-[var(--color-ink)] focus:border-[var(--color-brand)] focus:outline-none"
              />
            </div>

            <div>
              <label htmlFor="login-password" className="block text-sm font-medium text-[var(--color-ink)]">
                Password
              </label>
              <input
                id="login-password"
                name="password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2.5 text-sm text-[var(--color-ink)] focus:border-[var(--color-brand)] focus:outline-none"
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="mt-2 w-full rounded-lg bg-[var(--color-brand)] px-4 py-2.5 text-sm font-medium text-white transition hover:bg-[var(--color-brand-hover)] disabled:opacity-60"
            >
              {submitting ? "Signing in..." : "Sign in"}
            </button>
          </form>

          <p className="mt-8 text-xs text-[var(--color-ink-muted)]">
            Looking for the OpenAPI reference?{" "}
            <a href="/api/docs/" target="_blank" rel="noreferrer" className="font-medium text-[var(--color-brand)] underline">
              Open Swagger docs
            </a>
          </p>
        </div>
      </div>
    </div>
  );
}
