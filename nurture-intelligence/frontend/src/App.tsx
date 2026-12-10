import { BrowserRouter, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import { ToastProvider } from "./components/toast";
import { Empty } from "./components/ui";
import Dashboard from "./pages/Dashboard";
import Evaluation from "./pages/Evaluation";
import Profile from "./pages/Profile";
import Reports from "./pages/Reports";
import TenderDetail from "./pages/TenderDetail";
import Tenders from "./pages/Tenders";
import Upload from "./pages/Upload";

export default function App() {
  return (
    <ToastProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<Dashboard />} />
            <Route path="tenders" element={<Tenders />} />
            <Route path="tenders/:id" element={<TenderDetail />} />
            <Route path="upload" element={<Upload />} />
            <Route path="profile" element={<Profile />} />
            <Route path="evaluation" element={<Evaluation />} />
            <Route path="reports" element={<Reports />} />
            <Route path="*" element={<Empty title="Page not found" />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </ToastProvider>
  );
}
