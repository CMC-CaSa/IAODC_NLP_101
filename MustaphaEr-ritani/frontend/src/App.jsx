
import { useEffect, useState } from "react";
import AuthPage from "./pages/AuthPage";
import { SESSION_EXPIRED } from "./services/api";
import Sidebar from "./components/Sidebar";
import Dashboard from "./pages/Dashboard";
import UploadCV from "./components/UploadCV";
import JobForm from "./components/JobForm";
import MatchResult from "./components/MatchResult";
import CandidateRanking from "./components/CandidateRanking";

function App() {
  const [activePage, setActivePage] = useState("dashboard");
  const [token, setToken] = useState(() => localStorage.getItem("token"));

  const handleLogin = (newToken, username) => {
    localStorage.setItem("token", newToken);
    localStorage.setItem("username", username);
    setToken(newToken);
  };

  const handleLogout = () => {
    localStorage.removeItem("token");
    localStorage.removeItem("username");
    setActivePage("dashboard");
    setToken(null);
  };

  useEffect(() => {
    window.addEventListener(SESSION_EXPIRED, handleLogout);
    return () => window.removeEventListener(SESSION_EXPIRED, handleLogout);
  }, []);

  if (!token) return <AuthPage onLogin={handleLogin} />;

  const renderPage = () => {
    switch (activePage) {
      case "dashboard": return <Dashboard />;
      case "upload": return <UploadCV />;
      case "jobs": return <JobForm />;
      case "match": return <MatchResult />;
      case "ranking": return <CandidateRanking />;
      default: return <Dashboard />;
    }
  };

  return (
    <div className="app-layout">
      <Sidebar
        activePage={activePage}
        onNavigate={setActivePage}
        onLogout={handleLogout}
      />
      <main className="main-content fade-in">
        {renderPage()}
      </main>
    </div>
  );
}

export default App;
