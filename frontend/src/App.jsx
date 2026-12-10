
import { Navigate, Route, Routes, useNavigate } from "react-router-dom";
import { LogOut } from "lucide-react";

import Home from "./pages/customer/Home";
import AIChat from "./pages/customer/AIChat";
import Login from "./pages/Login";

import {
  Inventory,
  Orders,
  Customers,
  Insights,
  Suppliers,
  ShopkeeperAI,
  Updates,
  MailDrafter,
} from "./pages/shopkeeper/ShopkeeperPages";

import Dashboard from "./pages/shopkeeper/Dashboard";

import { CartProvider } from "./context/CartContext";
import { AuthProvider, useAuth } from "./context/AuthContext";
import ProtectedRoute from "./components/common/ProtectedRoute";
import ScrollEffects from "./components/common/ScrollEffects";

// Sends an authenticated user to their own homepage.
function RoleHomeRedirect() {
  const { user } = useAuth();

  if (!user) return <Navigate to="/login" replace />;

  return (
    <Navigate
      to={user.role === "shopkeeper" ? "/shopkeeper" : "/"}
      replace
    />
  );
}

// Small logout control visible on authenticated pages.
function SessionControl() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  if (!user) return null;

  const handleLogout = () => {
    logout();
    navigate("/login", { replace: true });
  };

  return (
    <button
      onClick={handleLogout}
      title={`Logged in as ${user.name} · Logout`}
      className="fixed bottom-5 right-5 z-[100] flex items-center gap-2 rounded-full bg-[#2C361D] px-4 py-3 text-xs font-semibold text-white shadow-lg transition hover:bg-[#965132]"
    >
      <LogOut size={15} />
      Logout
    </button>
  );
}

function AppRoutes() {
  return (
    <>
      <ScrollEffects />

      <Routes>
        {/* COMMON LOGIN */}
        <Route path="/login" element={<Login />} />

        {/* CUSTOMER PAGES */}
        <Route
          path="/"
          element={
            <ProtectedRoute role="customer">
              <Home />
            </ProtectedRoute>
          }
        />

        <Route
          path="/ai-shopping"
          element={
            <ProtectedRoute role="customer">
              <AIChat />
            </ProtectedRoute>
          }
        />

        {/* SHOPKEEPER PAGES */}
        <Route
          path="/shopkeeper"
          element={
            <ProtectedRoute role="shopkeeper">
              <Dashboard />
            </ProtectedRoute>
          }
        />

        <Route
          path="/shopkeeper/inventory"
          element={
            <ProtectedRoute role="shopkeeper">
              <Inventory />
            </ProtectedRoute>
          }
        />

        <Route
          path="/shopkeeper/orders"
          element={
            <ProtectedRoute role="shopkeeper">
              <Orders />
            </ProtectedRoute>
          }
        />

        <Route
          path="/shopkeeper/customers"
          element={
            <ProtectedRoute role="shopkeeper">
              <Customers />
            </ProtectedRoute>
          }
        />

        <Route
          path="/shopkeeper/insights"
          element={
            <ProtectedRoute role="shopkeeper">
              <Insights />
            </ProtectedRoute>
          }
        />

        <Route
          path="/shopkeeper/suppliers"
          element={
            <ProtectedRoute role="shopkeeper">
              <Suppliers />
            </ProtectedRoute>
          }
        />

        <Route
          path="/shopkeeper/ai"
          element={
            <ProtectedRoute role="shopkeeper">
              <ShopkeeperAI />
            </ProtectedRoute>
          }
        />

        <Route
          path="/shopkeeper/updates"
          element={
            <ProtectedRoute role="shopkeeper">
              <Updates />
            </ProtectedRoute>
          }
        />

        <Route
          path="/shopkeeper/mail-drafter"
          element={
            <ProtectedRoute role="shopkeeper">
              <MailDrafter />
            </ProtectedRoute>
          }
        />

        {/* FALLBACK */}
        <Route path="*" element={<RoleHomeRedirect />} />
      </Routes>

      <SessionControl />
    </>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <CartProvider>
        <AppRoutes />
      </CartProvider>
    </AuthProvider>
  );
}
