import { useState, type FormEvent } from "react";

type Props = {
  busy: boolean;
  error: string;
  onLogin: (email: string, password: string) => Promise<void>;
};

export default function LoginScreen({ busy, error, onLogin }: Props) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void onLogin(email, password);
  }

  return (
    <main className="auth-screen">
      <section className="auth-card" aria-labelledby="login-title">
        <a className="brand auth-brand" href="#dashboard" aria-label="OFI-AIP">
          <span className="brand-mark">O</span>
          <span>OFI<span className="brand-accent">·</span>AIP</span>
        </a>
        <p className="section-kicker">PROJECT WORKSPACE</p>
        <h1 id="login-title">Sign in</h1>
        <p className="auth-description">Use your invited implementation workspace account.</p>
        <form className="auth-form" onSubmit={submit}>
          <label htmlFor="login-email">Email address</label>
          <input
            id="login-email"
            type="email"
            autoComplete="username"
            required
            maxLength={320}
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
          <label htmlFor="login-password">Password</label>
          <input
            id="login-password"
            type="password"
            autoComplete="current-password"
            required
            maxLength={1024}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
          {error && <p className="auth-error" role="alert">{error}</p>}
          <button className="button button-primary" type="submit" disabled={busy}>
            {busy ? "Signing in…" : "Sign in"}
          </button>
        </form>
        <p className="auth-help">Accounts are created by an administrator. Contact them if you need access.</p>
      </section>
    </main>
  );
}
