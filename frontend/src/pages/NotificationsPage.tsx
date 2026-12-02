import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../services/api";
import type { NotificationItem } from "../types/api";
import { useLanguage } from "../state/LanguageContext";

export default function NotificationsPage() {
  const { t, locale } = useLanguage();
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [markingAll, setMarkingAll] = useState(false);
  const [error, setError] = useState("");
  const dateFormat = new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeStyle: "short" });
  const load = useCallback(async () => {
    setError("");
    try { setItems(await api.notifications()); }
    catch (err) { setError(err instanceof Error ? err.message : t("Could not load notifications.")); }
    finally { setLoading(false); }
  }, [t]);
  useEffect(() => { void load(); }, [load]);
  const unreadCount = items.filter(item => !item.is_read).length;
  async function markRead(item: NotificationItem) {
    if (item.is_read) return;
    setBusyId(item.id); setError("");
    try { const updated = await api.markNotificationRead(item.id); setItems(current => current.map(value => value.id === item.id ? updated : value)); }
    catch (err) { setError(err instanceof Error ? err.message : t("Could not mark notification as read.")); }
    finally { setBusyId(null); }
  }
  async function markAllRead() {
    setMarkingAll(true); setError("");
    try { await api.markAllNotificationsRead(); setItems(current => current.map(item => ({ ...item, is_read: true, read_at: new Date().toISOString() }))); }
    catch (err) { setError(err instanceof Error ? err.message : t("Could not mark notifications as read.")); }
    finally { setMarkingAll(false); }
  }
  function destination(item: NotificationItem) {
    if (item.report_id) return `/reports/${item.report_id}`;
    if (/community|post|comment|chat/i.test(item.event_type)) return "/community-connect";
    return null;
  }
  return <section className="panel notifications-page">
    <div className="panel-heading"><div><p className="eyebrow">{t("YOUR ACCOUNT")}</p><h1>{t("Notifications")}</h1><p className="muted">{t("Updates about your reports and community activity.")}</p></div><div className="notification-actions"><span className="muted" aria-live="polite">{unreadCount} {t("unread")}</span><button className="button button-quiet button-small" onClick={() => void markAllRead()} disabled={unreadCount === 0 || markingAll}>{markingAll ? t("Marking…") : t("Mark all as read")}</button></div></div>
    {error && <div className="form-error" role="alert">{error}<button className="button button-quiet button-small" onClick={() => void load()}>{t("Retry")}</button></div>}
    {loading ? <div className="empty-state" role="status" aria-live="polite">{t("Loading notifications…")}</div> : items.length === 0 ? <div className="empty-state"><div className="empty-icon">✓</div><h2>{t("You’re all caught up")}</h2><p>{t("New updates about your reports and community activity will appear here.")}</p></div> : <div className="notification-list">{items.map(item => {
      const to = destination(item);
      const content = <><span className={`notification-dot ${item.is_read ? "is-read" : "is-unread"}`} aria-hidden="true"/><div className="notification-copy"><div className="notification-title-row"><h2>{item.title}</h2>{!item.is_read && <span className="status-badge status-open">{t("New")}</span>}</div><p>{item.message}</p><time dateTime={item.created_at} title={dateFormat.format(new Date(item.created_at))}>{dateFormat.format(new Date(item.created_at))}</time>{to && <span className="notification-open-link">{item.report_id ? t("View report") : t("Open community activity")} →</span>}</div></>;
      return <article className={`notification-item ${item.is_read ? "read" : "unread"}`} key={item.id}>{to ? <Link className="notification-item-link" to={to} onClick={() => void markRead(item)}>{content}</Link> : <div className="notification-item-link">{content}</div>}{!item.is_read && <button className="button button-quiet button-small" onClick={() => void markRead(item)} disabled={busyId === item.id}>{busyId === item.id ? t("Saving…") : t("Mark as read")}</button>}</article>;
    })}</div>}
  </section>;
}
