
import { useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import {
  User,
  Lock,
  ArrowRight,
  Store,
  ShoppingBag,
  Eye,
  EyeOff,
  ShieldCheck,
} from "lucide-react";

import { useAuth } from "../context/AuthContext";
import BrandLogo from "../components/common/BrandLogo";

export default function Login() {
  const { user, login } = useAuth();
  const navigate = useNavigate();

  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  if (user) {
    return (
      <Navigate
        to={user.role === "shopkeeper" ? "/shopkeeper" : "/"}
        replace
      />
    );
  }

  const handleLogin = (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);

    const result = login(username, password);

    if (!result.success) {
      setError(result.message);
      setLoading(false);
      return;
    }

    navigate(
      result.role === "shopkeeper" ? "/shopkeeper" : "/",
      { replace: true }
    );
  };

  const fillDemo = (role) => {
    if (role === "customer") {
      setUsername("customer");
      setPassword("customer123");
    } else {
      setUsername("shopkeeper");
      setPassword("shopkeeper123");
    }

    setError("");
  };

  return (
    <main className="flex min-h-screen items-center justify-center bg-[#F4F0E6] px-4 py-8">
      <div className="grid w-full max-w-5xl overflow-hidden rounded-3xl bg-[#FAF8F2] shadow-xl md:grid-cols-2">

        {/* BRAND SECTION */}
        <section className="relative flex min-h-[280px] flex-col justify-between overflow-hidden bg-[#2C361D] p-8 text-[#F4F0E6] md:min-h-[620px] md:p-12">
          <div className="relative z-10">
            <BrandLogo />

            <p className="mt-3 text-xs uppercase tracking-[0.3em] text-[#CDB694]">
              Good things, closer to home.
            </p>
          </div>

          <div className="relative z-10 my-10">
            <p className="mb-4 text-xs uppercase tracking-[0.2em] text-[#CDB694]">
              Welcome to NEARLY
            </p>

            <h1 className="max-w-md font-serif text-4xl leading-tight md:text-5xl">
              Your neighbourhood, just a little closer.
            </h1>

            <p className="mt-5 max-w-sm text-sm leading-7 text-[#E0D9C9]">
              Shop everyday essentials or manage your local store,
              all from one simple platform.
            </p>
          </div>

          <p className="relative z-10 text-xs text-[#CDB694]">
            © {new Date().getFullYear()} NEARLY
          </p>

          <div className="absolute -bottom-20 -right-20 h-72 w-72 rounded-full border border-[#CDB694]/20" />
          <div className="absolute -bottom-10 -right-10 h-52 w-52 rounded-full border border-[#CDB694]/20" />
        </section>

        {/* LOGIN FORM */}
        <section className="flex items-center justify-center p-6 md:p-12">
          <div className="w-full max-w-md">

            <div className="mb-8">
              <p className="text-xs font-semibold uppercase tracking-widest text-[#965132]">
                Secure demo access
              </p>

              <h2 className="mt-2 font-serif text-3xl text-[#2C361D]">
                Welcome back
              </h2>

              <p className="mt-2 text-sm text-[#777568]">
                Sign in to continue to your NEARLY account.
              </p>
            </div>

            <form onSubmit={handleLogin} className="space-y-5">

              {/* USERNAME */}
              <div>
                <label className="mb-2 block text-sm font-semibold text-[#2C361D]">
                  Username
                </label>

                <div className="flex items-center gap-3 rounded-xl border border-[#DED7C8] bg-white px-4 focus-within:border-[#965132]">
                  <User size={18} className="text-[#97916D]" />

                  <input
                    required
                    autoComplete="username"
                    value={username}
                    onChange={(e) => {
                      setUsername(e.target.value);
                      setError("");
                    }}
                    placeholder="Enter your username"
                    className="w-full bg-transparent py-3.5 text-sm outline-none"
                  />
                </div>
              </div>

              {/* PASSWORD */}
              <div>
                <label className="mb-2 block text-sm font-semibold text-[#2C361D]">
                  Password
                </label>

                <div className="flex items-center gap-3 rounded-xl border border-[#DED7C8] bg-white px-4 focus-within:border-[#965132]">
                  <Lock size={18} className="text-[#97916D]" />

                  <input
                    required
                    autoComplete="current-password"
                    type={showPassword ? "text" : "password"}
                    value={password}
                    onChange={(e) => {
                      setPassword(e.target.value);
                      setError("");
                    }}
                    placeholder="Enter your password"
                    className="w-full bg-transparent py-3.5 text-sm outline-none"
                  />

                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    className="text-[#97916D]"
                    aria-label={showPassword ? "Hide password" : "Show password"}
                  >
                    {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                  </button>
                </div>
              </div>

              {/* ERROR */}
              {error && (
                <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
                  {error}
                </div>
              )}

              {/* SUBMIT */}
              <button
                type="submit"
                disabled={loading}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#2C361D] px-5 py-4 text-sm font-semibold text-white transition hover:bg-[#965132] disabled:opacity-60"
              >
                {loading ? "Signing in..." : "Sign In"}
                <ArrowRight size={17} />
              </button>
            </form>

            {/* DEMO LOGIN SHORTCUTS */}
            <div className="mt-7">
              <div className="mb-3 flex items-center gap-3">
                <div className="h-px flex-1 bg-[#DED7C8]" />
                <span className="text-[10px] uppercase tracking-wider text-[#97916D]">
                  Quick demo access
                </span>
                <div className="h-px flex-1 bg-[#DED7C8]" />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <button
                  type="button"
                  onClick={() => fillDemo("customer")}
                  className="flex items-center justify-center gap-2 rounded-xl border border-[#DED7C8] bg-white p-3 text-xs font-semibold text-[#2C361D] transition hover:border-[#965132]"
                >
                  <ShoppingBag size={16} />
                  Customer
                </button>

                <button
                  type="button"
                  onClick={() => fillDemo("shopkeeper")}
                  className="flex items-center justify-center gap-2 rounded-xl border border-[#DED7C8] bg-white p-3 text-xs font-semibold text-[#2C361D] transition hover:border-[#965132]"
                >
                  <Store size={16} />
                  Shopkeeper
                </button>
              </div>

              <p className="mt-4 text-center text-[11px] leading-5 text-[#97916D]">
                <ShieldCheck size={13} className="mr-1 inline" />
                Demo authentication · Backend not connected
              </p>
            </div>

          </div>
        </section>
      </div>
    </main>
  );
}
