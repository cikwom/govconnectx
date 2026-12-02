import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../state/AuthContext";
import ThemeToggle from "./ThemeToggle";
import LanguageSelector from "./LanguageSelector";
import { useEffect, useState } from "react";
import { api } from "../services/api";
import { useLanguage } from "../state/LanguageContext";

export default function AppShell() {
  const { user, signOut } = useAuth();
  const { setLanguage, t } = useLanguage();
  const [unreadNotifications, setUnreadNotifications] = useState(0);
  useEffect(() => {
    if (!user) { setUnreadNotifications(0); return; }
    let active = true;
    const refresh = () => api.unreadNotificationCount().then(value => { if (active) setUnreadNotifications(value.unread_count); }).catch(() => undefined);
    void refresh();
    const interval = window.setInterval(refresh, 60000);
    return () => { active = false; window.clearInterval(interval); };
  }, [user]);
  const staffUser = user?.role === "official" || user?.role === "department_admin" || user?.role === "supervisor";
  useEffect(() => {
    if (!user) return;
    api.preferences().then(value => {
      if (!localStorage.getItem("govconnectx_language")) setLanguage(value.preferred_language);
    }).catch(() => undefined);
  }, [user, setLanguage]);
  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">{t("Skip to main content")}</a>
      <header className="topbar">
        <NavLink className="brand" to="/"><span className="brand-mark">G</span><span>GovConnect<span className="brand-light"> Nigeria</span></span></NavLink>
        <div className="topbar-user">
          <NavLink className="admin-nav-link" to="/community-connect">Community Connect</NavLink>
          {user && <NavLink className="admin-nav-link" to="/community-services">{t("Community services")}</NavLink>}
          {staffUser && <NavLink className="admin-nav-link" to="/agency">{t("Agency operations")}</NavLink>}
          {user?.role === "system_admin" && <NavLink className="admin-nav-link" to="/admin">{t("Command Centre")}</NavLink>}
          {user && <NavLink className="admin-nav-link notification-nav-link" to="/notifications">{t("Notifications")}{unreadNotifications > 0 && <span className="notification-count" aria-label={`${unreadNotifications} unread notifications`}>{unreadNotifications > 99 ? "99+" : unreadNotifications}</span>}</NavLink>}
          {user && <NavLink className="admin-nav-link" to="/preferences">{t("Preferences")}</NavLink>}
          <LanguageSelector />
          <ThemeToggle />
          {user ? <><div className="user-copy"><strong>{user.full_name}</strong><span>{t(user.role.replaceAll("_", " "))}</span></div><button className="button button-quiet button-small" onClick={signOut}>{t("Sign out")}</button></> : <NavLink className="admin-nav-link" to="/login">Sign in</NavLink>}
        </div>
      </header>
      <main id="main-content" className="page-content" tabIndex={-1}><Outlet /></main>
      <footer className="footer legal-app-footer">
        <span>{t("GovConnect Nigeria · Making public services more accountable")}</span>
        <nav aria-label="Legal links"><NavLink to="/terms">Terms of Use</NavLink><NavLink to="/privacy">Privacy Notice</NavLink></nav>
      </footer>
    </div>
  );
}
