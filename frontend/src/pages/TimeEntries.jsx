import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import apiClient from "../api/client";

const MAX_MINUTES = 2_147_483_647;

function getErrorMessage(err, fallback) {
  const detail = err.response?.data?.detail;
  return typeof detail === "string" ? detail : fallback;
}

function getToday() {
  const today = new Date();
  const year = today.getFullYear();
  const month = String(today.getMonth() + 1).padStart(2, "0");
  const day = String(today.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

export default function TimeEntries() {
  const [tasks, setTasks] = useState([]);
  const [entries, setEntries] = useState([]);
  const [selectedTask, setSelectedTask] = useState("");
  const [minutes, setMinutes] = useState("");
  const [workedOn, setWorkedOn] = useState(getToday());
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [deletingId, setDeletingId] = useState(null);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  async function loadData() {
    setLoading(true);
    setError("");

    const [tasksResult, entriesResult] = await Promise.allSettled([
      apiClient.get("/tasks"),
      apiClient.get("/time-entries"),
    ]);

    if (tasksResult.status === "fulfilled") {
      const loadedTasks = tasksResult.value.data;
      setTasks(loadedTasks);

      if (loadedTasks.length > 0) {
        setSelectedTask((current) => current || String(loadedTasks[0].id));
      }
    }

    if (entriesResult.status === "fulfilled") {
      setEntries(entriesResult.value.data);
    }

    if (tasksResult.status === "rejected") {
      setError(
        getErrorMessage(tasksResult.reason, "Unable to load tasks. Please try again.")
      );
    } else if (entriesResult.status === "rejected") {
      setError(
        getErrorMessage(entriesResult.reason, "Unable to load time entries. Please try again.")
      );
    }

    setLoading(false);
  }

  useEffect(() => {
    loadData();
  }, []);

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setSuccess("");

    const numericMinutes = Number(minutes);

    if (!selectedTask) {
      setError("Please select a task.");
      return;
    }

    if (!Number.isInteger(numericMinutes) || numericMinutes <= 0) {
      setError("Minutes must be a whole number greater than zero.");
      return;
    }

    if (numericMinutes > MAX_MINUTES) {
      setError(
        `Minutes must not exceed ${MAX_MINUTES.toLocaleString("en-IN")}.`
      );
      return;
    }

    if (!workedOn) {
      setError("Please select the date you worked.");
      return;
    }

    setSubmitting(true);

    try {
      await apiClient.post("/time-entries", {
        task_id: Number(selectedTask),
        minutes: numericMinutes,
        worked_on: workedOn,
      });

      setMinutes("");
      setSuccess("Time entry added successfully.");
      await loadData();
    } catch (err) {
      setError(
        getErrorMessage(err, "Unable to save the time entry. Please try again.")
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function handleExportCsv() {
    setError("");
    setSuccess("");
    setExporting(true);

    try {
      const response = await apiClient.get(
        "/export/time-entries.csv",
        { responseType: "blob" }
      );

      const blob = new Blob([response.data], {
        type: "text/csv;charset=utf-8;",
      });
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement("a");

      link.href = url;
      link.download = "time-entries.csv";
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
      setSuccess("Time entries exported successfully.");
    } catch (err) {
      setError(
        getErrorMessage(
          err,
          "Unable to export time entries. Please try again."
        )
      );
    } finally {
      setExporting(false);
    }
  }

  async function handleDelete(entryId) {
    if (!window.confirm("Are you sure you want to delete this time entry?")) {
      return;
    }

    setError("");
    setSuccess("");
    setDeletingId(entryId);

    try {
      await apiClient.delete(`/time-entries/${entryId}`);
      setEntries((current) =>
        current.filter((entry) => entry.id !== entryId)
      );
      setSuccess("Time entry deleted successfully.");
    } catch (err) {
      setError(
        getErrorMessage(err, "Unable to delete the time entry. Please try again.")
      );
    } finally {
      setDeletingId(null);
    }
  }

  const taskTitles = new Map(tasks.map((task) => [task.id, task.title]));

  return (
    <>
      <header className="page-heading">
        <p className="eyebrow">WORKSPACE</p>
        <h1>Time Entries</h1>
        <p className="muted">
          Log the time you spend working on your tasks.
        </p>
      </header>

      <section className="panel">
        <h2>Log time</h2>

        {tasks.length === 0 && !loading ? (
          <div className="empty-state">
            <p>No tasks available. Create a task before logging time.</p>
            <Link to="/tasks">Go to Tasks</Link>
          </div>
        ) : (
          <form className="login-form" onSubmit={handleSubmit}>
            <label className="form-field">
              Task
              <select
                className="login-input"
                value={selectedTask}
                onChange={(event) => setSelectedTask(event.target.value)}
                required
                disabled={loading || submitting}
              >
                <option value="">Select a task</option>
                {tasks.map((task) => (
                  <option key={task.id} value={task.id}>
                    {task.title} (Project #{task.project_id})
                  </option>
                ))}
              </select>
            </label>

            <label className="form-field">
              Minutes
              <input
                className="login-input"
                type="number"
                min="1"
                max={MAX_MINUTES}
                step="1"
                value={minutes}
                onChange={(event) => setMinutes(event.target.value)}
                placeholder="e.g. 90"
                required
                disabled={submitting}
              />
            </label>

            <label className="form-field">
              Date worked
              <input
                className="login-input"
                type="date"
                value={workedOn}
                onChange={(event) => setWorkedOn(event.target.value)}
                required
                disabled={submitting}
              />
            </label>

            <button
              className="login-button"
              type="submit"
              disabled={loading || submitting || tasks.length === 0}
            >
              {submitting ? "Saving..." : "Log time"}
            </button>
          </form>
        )}
      </section>

      {error && (
        <p className="login-error" role="alert">
          {error}
        </p>
      )}

      {success && (
        <p className="success-message" role="status">
          {success}
        </p>
      )}

      <section className="panel">
        <div className="section-heading">
          <h2>Recorded time</h2>
          <button
            type="button"
            onClick={handleExportCsv}
            disabled={exporting}
          >
            {exporting ? "Exporting..." : "Export CSV"}
          </button>
        </div>

        {loading ? (
          <p className="muted" role="status">Loading time entries...</p>
        ) : entries.length === 0 ? (
          <div className="empty-state">
            <p>No time entries yet. Log your first entry above.</p>
          </div>
        ) : (
          <div className="table-container">
            <table>
              <thead>
                <tr>
                  <th>Task</th>
                  <th>Minutes</th>
                  <th>Hours</th>
                  <th>Date</th>
                  <th>Billing status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {entries.map((entry) => (
                  <tr key={entry.id}>
                    <td>{taskTitles.get(entry.task_id) || `Task #${entry.task_id}`}</td>
                    <td>{entry.minutes}</td>
                    <td>{(entry.minutes / 60).toFixed(2)}</td>
                    <td>{entry.worked_on}</td>
                    <td>{entry.billed ? "Billed" : "Not billed"}</td>
                    <td>
                      {entry.billed ? (
                        <span className="muted">Cannot delete</span>
                      ) : (
                        <button
                          className="delete-button"
                          type="button"
                          onClick={() => handleDelete(entry.id)}
                          disabled={deletingId === entry.id}
                        >
                          {deletingId === entry.id ? "Deleting..." : "Delete"}
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
