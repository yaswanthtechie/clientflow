import { useEffect, useState } from "react";
import apiClient from "../api/client";
import { formatCurrency } from "../utils/currency";

function Reports() {
  const [projectHours, setProjectHours] = useState([]);
  const [monthlyIncome, setMonthlyIncome] = useState([]);
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");
  const [appliedDates, setAppliedDates] = useState({
    from: "",
    to: "",
  });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;

    async function loadReports() {
      setLoading(true);
      setError("");

      try {
        const params = {};

        if (appliedDates.from) {
          params.from = appliedDates.from;
        }

        if (appliedDates.to) {
          params.to = appliedDates.to;
        }

        const [hoursResponse, incomeResponse] = await Promise.all([
          apiClient.get("/reports/project-hours", { params }),
          apiClient.get("/reports/income-by-month"),
        ]);

        if (!active) return;

        setProjectHours(hoursResponse.data);
        setMonthlyIncome(incomeResponse.data);
      } catch (err) {
        if (!active) return;

        const detail = err.response?.data?.detail;
        setError(
          typeof detail === "string"
            ? detail
            : "Unable to load reports. Please try again."
        );
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    }

    loadReports();

    return () => {
      active = false;
    };
  }, [appliedDates]);

  function handleFilterSubmit(event) {
    event.preventDefault();

    if (fromDate && toDate && fromDate > toDate) {
      setError("Start date cannot be after end date.");
      return;
    }

    setAppliedDates({
      from: fromDate,
      to: toDate,
    });
  }

  function clearFilters() {
    setFromDate("");
    setToDate("");
    setAppliedDates({ from: "", to: "" });
  }

  return (
    <>
      <header className="page-heading">
        <p className="eyebrow">ANALYTICS</p>
        <h1>Reports</h1>
        <p className="muted">
          Review project hours and monthly invoice income.
        </p>
      </header>

      <section className="panel reports-filter-panel">
        <h2>Project hours date range</h2>

        <form className="reports-filter-form" onSubmit={handleFilterSubmit}>
          <label className="form-field">
            From
            <input
              className="login-input"
              type="date"
              value={fromDate}
              onChange={(event) => setFromDate(event.target.value)}
            />
          </label>

          <label className="form-field">
            To
            <input
              className="login-input"
              type="date"
              value={toDate}
              onChange={(event) => setToDate(event.target.value)}
            />
          </label>

          <button className="login-button" type="submit" disabled={loading}>
            Apply filters
          </button>

          <button
            className="secondary-button"
            type="button"
            onClick={clearFilters}
            disabled={loading}
          >
            Clear
          </button>
        </form>
      </section>

      {loading && (
        <p className="muted" role="status">
          Loading reports...
        </p>
      )}

      {error && (
        <div className="panel reports-error" role="alert">
          <p>{error}</p>
          <button
            className="secondary-button"
            type="button"
            onClick={() => setAppliedDates({ ...appliedDates })}
          >
            Retry
          </button>
        </div>
      )}

      {!loading && !error && (
        <>
          <section className="panel reports-panel">
            <div className="reports-section-heading">
              <div>
                <p className="eyebrow">TIME TRACKING</p>
                <h2>Project Hours</h2>
              </div>
              <p className="muted">{projectHours.length} projects</p>
            </div>

            {projectHours.length === 0 ? (
              <p className="empty-state">No projects found.</p>
            ) : (
              <div className="table-container">
                <table>
                  <thead>
                    <tr>
                      <th>Project</th>
                      <th>Client</th>
                      <th>Total Hours</th>
                      <th>Billed Hours</th>
                      <th>Unbilled Hours</th>
                    </tr>
                  </thead>
                  <tbody>
                    {projectHours.map((project) => (
                      <tr key={project.project_id}>
                        <td>{project.project_name}</td>
                        <td>{project.client_name}</td>
                        <td>{(project.total_minutes / 60).toFixed(2)}</td>
                        <td>{(project.billed_minutes / 60).toFixed(2)}</td>
                        <td>{(project.unbilled_minutes / 60).toFixed(2)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section className="panel reports-panel">
            <div className="reports-section-heading">
              <div>
                <p className="eyebrow">FINANCIAL SUMMARY</p>
                <h2>Income by Month</h2>
              </div>
              <p className="muted">Last 12 months</p>
            </div>

            <div className="table-container">
              <table>
                <thead>
                  <tr>
                    <th>Month</th>
                    <th>Invoiced</th>
                    <th>Paid</th>
                  </tr>
                </thead>
                <tbody>
                  {monthlyIncome.map((month) => (
                    <tr key={month.month}>
                      <td>{month.month}</td>
                      <td>{formatCurrency(month.invoiced_cents)}</td>
                      <td>{formatCurrency(month.paid_cents)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <p className="muted reports-note">
              Invoiced amounts use invoice issue dates. Paid amounts use
              recorded payment dates. Older paid invoices without a payment
              date are not included in paid totals.
            </p>
          </section>
        </>
      )}
    </>
  );
}

export default Reports;
