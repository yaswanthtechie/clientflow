import { useEffect, useState } from "react";
import { NavLink, Route, Routes, useNavigate, useLocation } from "react-router-dom";
import apiClient from "./api/client";
import ProtectedRoute from "./components/ProtectedRoute";
import GuestRoute from "./components/GuestRoute";
import Clients from "./pages/Clients";
import Projects from "./pages/Projects";
import Tasks from "./pages/Tasks";
import TimeEntries from "./pages/TimeEntries";
import Invoices from "./pages/Invoices";
import Reports from "./pages/Reports";
import { formatCurrency } from "./utils/currency";

const pages = [
  { to: "/", label: "Dashboard", end: true },
  { to: "/clients", label: "Clients" },
  { to: "/projects", label: "Projects" },
  { to: "/tasks", label: "Tasks" },
  { to: "/time-entries", label: "Time Entries" },
  { to: "/invoices", label: "Invoices" },
  { to: "/reports", label: "Reports" },
];

function Dashboard() {
  const [health, setHealth] = useState({
    state: "checking",
    message: "Checking API connection...",
  });

  const [dashboard, setDashboard] = useState(null);
  const [dashboardState, setDashboardState] = useState("loading");
  const [dashboardError, setDashboardError] = useState("");
  const [retryCount, setRetryCount] = useState(0);

  useEffect(() => {
    let active = true;

    apiClient
      .get("/health")
      .then(({ data }) => {
        if (!active) return;

        if (data?.status === "ok") {
          setHealth({ state: "online", message: "API is online" });
        } else {
          setHealth({
            state: "offline",
            message: "API returned an unexpected health status.",
          });
        }
      })
      .catch(() => {
        if (active) {
          setHealth({
            state: "offline",
            message: "API is unavailable. Start the backend and try again.",
          });
        }
      });

    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;

    setDashboardState("loading");
    setDashboardError("");

    apiClient
      .get("/dashboard")
      .then(({ data }) => {
        if (!active) return;

        setDashboard(data);
        setDashboardState("success");
      })
      .catch((err) => {
        if (!active) return;

        const detail = err.response?.data?.detail;

        setDashboardError(
          typeof detail === "string"
            ? detail
            : "Unable to load dashboard metrics. Please try again."
        );
        setDashboardState("error");
      });

    return () => {
      active = false;
    };
  }, [retryCount]);

  const metrics = [
    {
      label: "Total Clients",
      value: dashboard?.total_clients ?? 0,
    },
    {
      label: "Active Projects",
      value: dashboard?.active_projects ?? 0,
    },
    {
      label: "Hours This Month",
      value: `${Number(
        dashboard?.total_hours_logged_this_month ?? 0
      ).toFixed(2)} hrs`,
    },
    {
      label: "Unpaid (Draft and Sent)",
      value: formatCurrency(
        dashboard?.invoice_totals?.unpaid_cents ?? 0
      ),
    },
    {
      label: "Paid Invoices",
      value: formatCurrency(
        dashboard?.invoice_totals?.paid_cents ?? 0
      ),
    },
    {
      label: "Overdue invoices",
      value: dashboard?.invoice_totals?.overdue_count ?? 0,
      description: formatCurrency(
        dashboard?.invoice_totals?.overdue_cents ?? 0
      ),
    },
    {
      label: "Income this month",
      value: formatCurrency(
        dashboard?.invoice_totals?.income_this_month_cents ?? 0
      ),
    },
  ];

  return (
    <>
      <header className="page-heading">
        <p className="eyebrow">OVERVIEW</p>
        <h1>Welcome to ClientFlow</h1>
        <p className="muted">
          Manage your freelance work, projects, and invoices in one place.
        </p>
      </header>

      <section className="metrics-grid" aria-label="Dashboard metrics">
        {dashboardState === "loading" && (
          <p className="muted" role="status">
            Loading dashboard metrics...
          </p>
        )}

        {dashboardState === "error" && (
          <div className="panel dashboard-error" role="alert">
            <p>{dashboardError}</p>
            <button
              type="button"
              className="login-button"
              onClick={() => setRetryCount((count) => count + 1)}
            >
              Retry
            </button>
          </div>
        )}

        {dashboardState === "success" &&
          metrics.map((metric) => (
            <article className="panel metric-card" key={metric.label}>
              <p className="eyebrow">{metric.label}</p>
              <h2>{metric.value}</h2>
              {metric.description && (
                <p className="muted">{metric.description}</p>
              )}
            </article>
          ))}
      </section>

      <section className="dashboard-grid">
        <article className="panel">
          <p className="eyebrow">SYSTEM STATUS</p>
          <h2>Backend connection</h2>
          <p className="health-status" role="status" aria-live="polite">
            <span className={`status-dot ${health.state}`} aria-hidden="true" />
            {health.message}
          </p>
          <code className="endpoint-label">GET /health</code>
        </article>
      </section>
    </>
  );
}

function Login() {
  const navigate = useNavigate();
  const location = useLocation();
  const registered = location.state?.registered;
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");

    const cleanEmail = email.trim();

    if (!cleanEmail || !password) {
      setError("Please enter your email and password.");
      return;
    }

    setLoading(true);

    try {
      const response = await apiClient.post("/auth/login", {
        email: cleanEmail,
        password,
      });

      const accessToken = response.data?.access_token;

      if (!accessToken) {
        throw new Error("The server did not return an access token.");
      }

      localStorage.setItem("access_token", accessToken);
      const from = location.state?.from;
      const destination = from
        ? `${from.pathname}${from.search || ""}${from.hash || ""}`
        : "/";
      navigate(destination, { replace: true });
    } catch (err) {
      if (err.response?.status === 401) {
        setError("Invalid email or password. Please try again.");
      } else if (err.response?.status === 422) {
        setError("Please enter a valid email and password.");
      } else if (err.response) {
        setError("Login failed. Please try again later.");
      } else {
        setError("Unable to connect to the server. Check the backend.");
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="login-panel">
      <div className="login-heading">
        <p className="eyebrow">CLIENTFLOW ACCOUNT</p>
        <h1>Welcome back</h1>
        <p className="muted">Sign in to access your workspace.</p>
      </div>

      {registered && !error && (
        <p className="success-message" role="status">
          Registration successful! Please sign in.
        </p>
      )}

      <form className="login-form" onSubmit={handleSubmit}>
        <label className="form-field">
          Email address
          <input
            className="login-input"
            type="email"
            placeholder="you@example.com"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            autoComplete="email"
            maxLength={255}
            required
          />
        </label>

        <label className="form-field">
          Password
          <input
            className="login-input"
            type="password"
            placeholder="Enter your password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete="current-password"
            maxLength={128}
            required
          />
        </label>

        {error && (
          <p className="login-error" role="alert">
            {error}
          </p>
        )}

        <button
          className="login-button"
          type="submit"
          disabled={loading}
        >
          {loading ? "Signing in..." : "Sign in"}
        </button>
      </form>

      <p className="muted auth-switch">
        Don't have an account? <NavLink to="/register">Create account</NavLink>
      </p>
    </section>
  );
}

function Register() {
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");

    const cleanEmail = email.trim().toLowerCase();

    if (password.length < 8 || password.length > 128) {
      setError("Password must be between 8 and 128 characters.");
      return;
    }

    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    setLoading(true);

    try {
      await apiClient.post("/auth/register", {
        email: cleanEmail,
        password,
      });

      navigate("/login", {
        replace: true,
        state: { registered: true },
      });
    } catch (err) {
      if (err.response?.status === 409) {
        setError("This email is already registered. Please sign in.");
      } else if (err.response?.status === 422) {
        setError("Please enter a valid email and password.");
      } else if (err.response) {
        setError("Registration failed. Please try again later.");
      } else {
        setError("Unable to connect to the server. Check the backend.");
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="login-panel">
      <div className="login-heading">
        <p className="eyebrow">CLIENTFLOW ACCOUNT</p>
        <h1>Create your account</h1>
        <p className="muted">Register to start managing your workspace.</p>
      </div>

      <form className="login-form" onSubmit={handleSubmit}>
        <label className="form-field">
          Email address
          <input
            className="login-input"
            type="email"
            placeholder="you@example.com"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            autoComplete="email"
            maxLength={255}
            required
          />
        </label>

        <label className="form-field">
          Password
          <input
            className="login-input"
            type="password"
            placeholder="Minimum 8 characters"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete="new-password"
            minLength={8}
            maxLength={128}
            required
          />
        </label>

        <label className="form-field">
          Confirm password
          <input
            className="login-input"
            type="password"
            placeholder="Re-enter your password"
            value={confirmPassword}
            onChange={(event) => setConfirmPassword(event.target.value)}
            autoComplete="new-password"
            maxLength={128}
            required
          />
        </label>

        {error && (
          <p className="login-error" role="alert">
            {error}
          </p>
        )}

        <button className="login-button" type="submit" disabled={loading}>
          {loading ? "Creating account..." : "Create account"}
        </button>
      </form>

      <p className="muted auth-switch">
        Already have an account? <NavLink to="/login">Sign in</NavLink>
      </p>
    </section>
  );
}

function NotFound() {
  return (
    <section className="panel">
      <h1>404 &mdash; Page not found</h1>
      <NavLink to="/">Return to dashboard</NavLink>
    </section>
  );
}

export default function App() {
  const navigate = useNavigate();
  const isAuthenticated = Boolean(localStorage.getItem("access_token"));

  function handleLogout() {
    localStorage.removeItem("access_token");
    navigate("/login", { replace: true });
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <NavLink to="/" className="brand">
          <strong>ClientFlow</strong>
        </NavLink>

        <p className="nav-caption">WORKSPACE</p>

        <nav className="main-navigation" aria-label="Main navigation">
          {pages.map((page) => (
            <NavLink
              key={page.to}
              to={page.to}
              end={page.end}
              className={({ isActive }) =>
                `nav-link${isActive ? " active" : ""}`
              }
            >
              {page.label}
            </NavLink>
          ))}
        </nav>

        <div className="sidebar-bottom">
          {isAuthenticated ? (
            <button className="logout-button" type="button" onClick={handleLogout}>
              Logout
            </button>
          ) : (
            <NavLink to="/login">Login</NavLink>
          )}
        </div>
      </aside>

      <main className="main-content">
        {/* TODO: Replace hardcoded workspace text with dynamic workspace data. */}
        <header className="topbar">ClientFlow / Workspace</header>

        <div className="content-container">
          <Routes>
            <Route element={<GuestRoute />}>
              <Route path="/login" element={<Login />} />
              <Route path="/register" element={<Register />} />
            </Route>

            <Route element={<ProtectedRoute />}>
              <Route path="/" element={<Dashboard />} />
              <Route path="/clients" element={<Clients />} />
              <Route path="/projects" element={<Projects />} />
              <Route path="/tasks" element={<Tasks />} />
              <Route path="/time-entries" element={<TimeEntries />} />
              <Route path="/invoices" element={<Invoices />} />
              <Route path="/reports" element={<Reports />} />
              <Route path="*" element={<NotFound />} />
            </Route>
          </Routes>
        </div>
      </main>
    </div>
  );
}
