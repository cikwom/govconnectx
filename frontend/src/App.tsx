import { Navigate, Route, Routes } from "react-router-dom";
import AppShell from "./components/AppShell";
import ProtectedRoute from "./components/ProtectedRoute";
import AdminDashboardPage from "./pages/AdminDashboardPage";
import AgencyDashboardPage from "./pages/AgencyDashboardPage";
import DashboardPage from "./pages/DashboardPage";
import NotificationsPage from "./pages/NotificationsPage";
import CommunityServicesPage from "./pages/CommunityServicesPage";
import CommunityConnectPage from "./pages/CommunityConnectPage";
import CommunityPostDetailPage from "./pages/CommunityPostDetailPage";
import CommunityChatPage from "./pages/CommunityChatPage";
import HomePage from "./pages/HomePage";
import LegalPage from "./pages/LegalPage";
import LoginPage from "./pages/LoginPage";
import RegisterPage from "./pages/RegisterPage";
import ReportDetailPage from "./pages/ReportDetailPage";
import PreferencesPage from "./pages/PreferencesPage";
import TransparencyPage from "./pages/TransparencyPage";
import ForgotPasswordPage from "./pages/ForgotPasswordPage";
import ResetPasswordPage from "./pages/ResetPasswordPage";
import StaffInvitationPage from "./pages/StaffInvitationPage";

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<HomePage />} />
      <Route path="/transparency" element={<TransparencyPage />} />
      <Route path="/terms" element={<LegalPage />} />
      <Route path="/privacy" element={<LegalPage />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/admin/login" element={<LoginPage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route path="/reset-password" element={<ResetPasswordPage />} />
      <Route path="/staff-invitation" element={<StaffInvitationPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route element={<AppShell />}>
        <Route path="/community-connect" element={<CommunityConnectPage />} />
        <Route path="/community-posts/:postId" element={<CommunityPostDetailPage />} />
      </Route>
      <Route element={<ProtectedRoute />}>
        <Route element={<AppShell />}>
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route path="/notifications" element={<NotificationsPage />} />
          <Route path="/agency" element={<AgencyDashboardPage />} />
          <Route path="/community-services" element={<CommunityServicesPage />} />
          <Route path="/community-chat/:communityCode" element={<CommunityChatPage />} />
          <Route path="/preferences" element={<PreferencesPage />} />
          <Route path="/admin" element={<AdminDashboardPage />} />
          <Route path="/reports/:reportId" element={<ReportDetailPage />} />
        </Route>
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
