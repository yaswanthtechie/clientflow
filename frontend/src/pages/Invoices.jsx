
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import apiClient from "../api/client";
import { formatCurrency } from "../utils/currency";

function getErrorMessage(err, fallback) {
  const detail = err.response?.data?.detail;
  return typeof detail === "string" ? detail : fallback;
}

function formatInvoiceDate(value) {
  if (!value) return "?";

  return new Date(`${value}T00:00:00`).toLocaleDateString("en-IN");
}

export default function Invoices() {
  const [clients, setClients] = useState([]);
  const [selectedClient, setSelectedClient] = useState("");
  const [unbilledEntries, setUnbilledEntries] = useState([]);
  const [invoices, setInvoices] = useState([]);
  const [selectedEntries, setSelectedEntries] = useState([]);
  const [loading, setLoading] = useState(true);
  const [entriesLoading, setEntriesLoading] = useState(false);
  const [creating, setCreating] = useState(false);
  const [updatingId, setUpdatingId] = useState(null);
  const [deletingId, setDeletingId] = useState(null);
  const [downloadingId, setDownloadingId] = useState(null);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const latestEntriesRequest = useRef(0);

  async function loadInvoices() {
    const [invoiceResult, clientResult] = await Promise.all([
      apiClient.get("/invoices"),
      apiClient.get("/clients"),
    ]);

    setInvoices(invoiceResult.data);
    setClients(clientResult.data);
  }

  async function loadUnbilledEntries(clientId) {
    const requestId = latestEntriesRequest.current + 1;
    latestEntriesRequest.current = requestId;

    if (!clientId) {
      setUnbilledEntries([]);
      setEntriesLoading(false);
      return;
    }

    setEntriesLoading(true);
    setError("");
    setSelectedEntries([]);

    try {
      const [projectsResult, tasksResult, entriesResult] =
        await Promise.all([
          apiClient.get("/projects", {
            params: { client_id: Number(clientId) },
          }),
          apiClient.get("/tasks"),
          apiClient.get("/time-entries"),
        ]);

      if (requestId !== latestEntriesRequest.current) return;

      const projectIds = new Set(
        projectsResult.data.map((project) => project.id)
      );

      const taskIds = new Set(
        tasksResult.data
          .filter((task) => projectIds.has(task.project_id))
          .map((task) => task.id)
      );

      const taskTitles = new Map(
        tasksResult.data.map((task) => [task.id, task.title])
      );

      const availableEntries = entriesResult.data
        .filter((entry) => !entry.billed && taskIds.has(entry.task_id))
        .map((entry) => ({
          ...entry,
          task_title: taskTitles.get(entry.task_id),
        }));

      setUnbilledEntries(availableEntries);
    } catch (err) {
      if (requestId !== latestEntriesRequest.current) return;

      setError(
        getErrorMessage(
          err,
          "Unable to load unbilled time entries. Please try again."
        )
      );
      setUnbilledEntries([]);
    } finally {
      if (requestId === latestEntriesRequest.current) {
        setEntriesLoading(false);
      }
    }
  }

  useEffect(() => {
    let active = true;

    async function initialize() {
      setLoading(true);
      setError("");

      try {
        const [invoiceResult, clientResult] = await Promise.all([
          apiClient.get("/invoices"),
          apiClient.get("/clients"),
        ]);

        if (!active) return;

        setInvoices(invoiceResult.data);
        setClients(clientResult.data);
      } catch (err) {
        if (active) {
          setError(
            getErrorMessage(
              err,
              "Unable to load invoices and clients. Please try again."
            )
          );
        }
      } finally {
        if (active) setLoading(false);
      }
    }

    initialize();

    return () => {
      active = false;
    };
  }, []);

  function handleClientChange(event) {
    const clientId = event.target.value;

    setSelectedClient(clientId);
    setSelectedEntries([]);
    setSuccess("");
    setError("");

    loadUnbilledEntries(clientId);
  }

  function toggleEntry(entryId) {
    setSelectedEntries((current) =>
      current.includes(entryId)
        ? current.filter((id) => id !== entryId)
        : [...current, entryId]
    );
  }

  async function handleCreateInvoice(event) {
    event.preventDefault();
    setError("");
    setSuccess("");

    if (!selectedClient) {
      setError("Please select a client.");
      return;
    }

    if (selectedEntries.length === 0) {
      setError("Please select at least one unbilled time entry.");
      return;
    }

    setCreating(true);

    try {
      await apiClient.post("/invoices", {
        client_id: Number(selectedClient),
        time_entry_ids: selectedEntries,
      });

      setSuccess("Invoice created successfully.");
      setSelectedEntries([]);

      const refreshResults = await Promise.allSettled([
        loadInvoices(),
        loadUnbilledEntries(selectedClient),
      ]);

      if (refreshResults[0].status === "rejected") {
        setError(
          "Invoice was created, but the invoice list could not be refreshed. Please reload the page."
        );
      }
    } catch (err) {
      setError(
        getErrorMessage(
          err,
          "Unable to create invoice. Please try again."
        )
      );
    } finally {
      setCreating(false);
    }
  }

  async function handleStatusChange(invoiceId, newStatus) {
    setError("");
    setSuccess("");
    setUpdatingId(invoiceId);

    try {
      const response = await apiClient.patch(
        `/invoices/${invoiceId}/status`,
        { status: newStatus }
      );

      setInvoices((current) =>
        current.map((invoice) =>
          invoice.id === invoiceId ? response.data : invoice
        )
      );

      setSuccess("Invoice status updated successfully.");
    } catch (err) {
      setError(
        getErrorMessage(
          err,
          "Unable to update invoice status. Please try again."
        )
      );
    } finally {
      setUpdatingId(null);
    }
  }

  async function handleDownloadPdf(invoice) {
    setError("");
    setSuccess("");
    setDownloadingId(invoice.id);

    try {
      const response = await apiClient.get(
        `/invoices/${invoice.id}/pdf`,
        { responseType: "blob" }
      );

      const blob = new Blob([response.data], {
        type: "application/pdf",
      });
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement("a");

      link.href = url;
      link.download =
        `${invoice.invoice_number || `INV-${String(invoice.id).padStart(4, "0")}`}.pdf`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      setError(
        getErrorMessage(
          err,
          "Unable to download invoice PDF. Please try again."
        )
      );
    } finally {
      setDownloadingId(null);
    }
  }

  async function handleDelete(invoiceId) {
    if (!window.confirm("Are you sure you want to delete this invoice?")) {
      return;
    }

    setError("");
    setSuccess("");
    setDeletingId(invoiceId);

    try {
      await apiClient.delete(`/invoices/${invoiceId}`);

      setInvoices((current) =>
        current.filter((invoice) => invoice.id !== invoiceId)
      );

      setSuccess("Invoice deleted successfully.");

      if (selectedClient) {
        await loadUnbilledEntries(selectedClient);
      }
    } catch (err) {
      setError(
        getErrorMessage(
          err,
          "Unable to delete invoice. Please try again."
        )
      );
    } finally {
      setDeletingId(null);
    }
  }

  const selectedTotalMinutes = unbilledEntries
    .filter((entry) => selectedEntries.includes(entry.id))
    .reduce((total, entry) => total + entry.minutes, 0);

  const selectedClientData = clients.find(
    (client) => client.id === Number(selectedClient)
  );

  const estimatedTotal =
    selectedClientData && selectedTotalMinutes
      ? Math.floor(
          (
            selectedTotalMinutes *
              selectedClientData.hourly_rate_cents +
            30
          ) / 60
        )
      : 0;

  return (
    <>
      <header className="page-heading">
        <p className="eyebrow">WORKSPACE</p>
        <h1>Invoices</h1>
        <p className="muted">
          Create invoices from unbilled time and track payments.
        </p>
      </header>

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
        <h2>Create invoice</h2>

        {loading ? (
          <p className="muted">Loading clients...</p>
        ) : clients.length === 0 ? (
          <div className="empty-state">
            <p>
              No clients available. Add a client before creating an invoice.
            </p>
            <Link to="/clients">Go to Clients</Link>
          </div>
        ) : (
          <form className="login-form" onSubmit={handleCreateInvoice}>
            <label className="form-field">
              Client
              <select
                className="login-input"
                value={selectedClient}
                onChange={handleClientChange}
                disabled={creating}
                required
              >
                <option value="">Select a client</option>
                {clients.map((client) => (
                  <option key={client.id} value={client.id}>
                    {client.name}
                  </option>
                ))}
              </select>
            </label>

            {selectedClient && (
              <>
                <h3>Unbilled time entries</h3>

                {entriesLoading ? (
                  <p className="muted">
                    Loading unbilled time entries...
                  </p>
                ) : unbilledEntries.length === 0 ? (
                  <div className="empty-state">
                    <p>No unbilled time entries for this client.</p>
                  </div>
                ) : (
                  <div className="table-container">
                    <table>
                      <thead>
                        <tr>
                          <th>Select</th>
                          <th>Task</th>
                          <th>Minutes</th>
                          <th>Hours</th>
                          <th>Date worked</th>
                        </tr>
                      </thead>

                      <tbody>
                        {unbilledEntries.map((entry) => (
                          <tr key={entry.id}>
                            <td>
                              <input
                                type="checkbox"
                                checked={selectedEntries.includes(entry.id)}
                                onChange={() => toggleEntry(entry.id)}
                                disabled={creating}
                                aria-label={`Select time entry ${entry.id}`}
                              />
                            </td>
                            <td>
                              {entry.task_title || `Task #${entry.task_id}`}
                            </td>
                            <td>{entry.minutes}</td>
                            <td>{(entry.minutes / 60).toFixed(2)}</td>
                            <td>{entry.worked_on}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                {selectedEntries.length > 0 && (
                  <p className="muted">
                    Selected: {selectedEntries.length} entries |{" "}
                    {selectedTotalMinutes} minutes | Estimated total:{" "}
                    {formatCurrency(estimatedTotal)}
                  </p>
                )}

                <button
                  className="login-button"
                  type="submit"
                  disabled={
                    creating ||
                    entriesLoading ||
                    selectedEntries.length === 0
                  }
                >
                  {creating ? "Creating invoice..." : "Create invoice"}
                </button>
              </>
            )}
          </form>
        )}
      </section>

      <section className="panel">
        <h2>Invoice history</h2>

        {loading ? (
          <p className="muted" role="status">
            Loading invoices...
          </p>
        ) : invoices.length === 0 ? (
          <div className="empty-state">
            <p>No invoices yet. Create your first invoice above.</p>
          </div>
        ) : (
          <div className="table-container">
            <table>
              <thead>
                <tr>
                  <th>Invoice</th>
                  <th>Client</th>
                  <th>Total</th>
                  <th>Status</th>
                  <th>Issue date</th>
                  <th>Due date</th>
                  <th>Actions</th>
                </tr>
              </thead>

              <tbody>
                {invoices.map((invoice) => {
                  const client = clients.find(
                    (item) => item.id === invoice.client_id
                  );

                  return (
                    <tr key={invoice.id}>
                      <td>
                        {invoice.invoice_number ||
                          `INV-${String(invoice.id).padStart(4, "0")}`}
                      </td>
                      <td>
                        {client?.name || `Client #${invoice.client_id}`}
                      </td>
                      <td>{formatCurrency(invoice.total_cents)}</td>

                      <td>
                        <select
                          className="login-input"
                          value={invoice.status}
                          onChange={(event) =>
                            handleStatusChange(
                              invoice.id,
                              event.target.value
                            )
                          }
                          disabled={updatingId === invoice.id}
                          aria-label={`Status for invoice ${invoice.id}`}
                        >
                          {(invoice.status === "draft"
                            ? ["draft", "sent"]
                            : invoice.status === "sent"
                              ? ["sent", "draft", "paid"]
                              : ["paid"]
                          ).map((invoiceStatus) => (
                            <option
                              key={invoiceStatus}
                              value={invoiceStatus}
                            >
                              {invoiceStatus.charAt(0).toUpperCase() +
                                invoiceStatus.slice(1)}
                            </option>
                          ))}
                        </select>
                      </td>

                      <td>{formatInvoiceDate(invoice.issue_date)}</td>

                      <td>
                        {formatInvoiceDate(invoice.due_date)}
                        {invoice.is_overdue && (
                          <span className="overdue-label">OVERDUE</span>
                        )}
                      </td>

                      <td>
                        <button
                          type="button"
                          onClick={() => handleDownloadPdf(invoice)}
                          disabled={downloadingId === invoice.id}
                        >
                          {downloadingId === invoice.id
                            ? "Downloading..."
                            : "Download PDF"}
                        </button>

                        {invoice.status === "paid" ? (
                          <span className="muted">
                            Cannot delete paid
                          </span>
                        ) : (
                          <button
                            className="delete-button"
                            type="button"
                            onClick={() => handleDelete(invoice.id)}
                            disabled={deletingId === invoice.id}
                          >
                            {deletingId === invoice.id
                              ? "Deleting..."
                              : "Delete"}
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
