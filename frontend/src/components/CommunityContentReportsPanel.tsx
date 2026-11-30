import { useEffect, useState } from "react";
import { api } from "../services/api";
import type { CommunityContentReportItem } from "../types/api";

export default function CommunityContentReportsPanel() {
  const [items, setItems] = useState<CommunityContentReportItem[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<number | null>(null);
  const [note, setNote] = useState<Record<number, string>>({});

  async function load() {
    try { const result = await api.communityContentReports(); setItems(result.items ?? []); setError(""); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Could not load community reports."); }
  }
  useEffect(() => { void load(); }, []);

  async function review(item: CommunityContentReportItem, status: "actioned" | "dismissed") {
    const moderatorNote = (note[item.id] ?? "").trim();
    if (moderatorNote.length < 5) { setError("Add a moderation note of at least 5 characters before reviewing."); return; }
    setBusy(item.id); setError("");
    try { await api.reviewCommunityContentReport(item.id, status, moderatorNote); await load(); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Could not review this report."); }
    finally { setBusy(null); }
  }

  return <section className="panel" aria-labelledby="community-content-reports-heading">
    <div className="panel-heading"><div><h2 id="community-content-reports-heading">Community content reports</h2><p className="muted">Private reports submitted by citizens. Reporter names are visible only to authorised moderators.</p></div><span className="admin-count">{items.length} open</span></div>
    {error && <p className="form-error" role="alert">{error}</p>}
    {items.length === 0 ? <p className="empty-state">No community content reports are awaiting review.</p> : <div className="report-list">{items.map(item => <article className="report-row" key={item.id}>
      <div className="report-main"><div className="report-title-line"><h3>Report #{item.id} · {item.target_type} #{item.target_id}</h3><span className="status-badge">{item.reason.replaceAll("_", " ")}</span></div>
        <p>{item.target_body}</p><small>Author: {item.target_author} · Reported by: {item.reporter} · {new Date(item.created_at).toLocaleString()}</small>
        {item.details && <p className="muted">Citizen context: {item.details}</p>}
        <label>Moderator note<textarea minLength={5} maxLength={1000} value={note[item.id] ?? ""} onChange={event => setNote(current => ({ ...current, [item.id]: event.target.value }))} placeholder="Explain the moderation decision…" /></label>
        <div className="form-actions"><button type="button" className="button button-primary button-small" disabled={busy === item.id} onClick={() => void review(item, "actioned")}>Hide content and action report</button><button type="button" className="button button-quiet button-small" disabled={busy === item.id} onClick={() => void review(item, "dismissed")}>Dismiss report</button></div>
      </div></article>)}</div>}
  </section>;
}
