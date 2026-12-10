
import { createContext, useContext, useState } from "react";

const AuthContext = createContext(null);

// Demo accounts for presentation/testing.
// Replace this with backend authentication before production.
const DEMO_ACCOUNTS = [
  {
    username: "customer",
    password: "customer123",
    role: "customer",
    name: "Demo Customer",
  },
  {
    username: "shopkeeper",
    password: "shopkeeper123",
    role: "shopkeeper",
    name: "Demo Shopkeeper",
  },
];

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem("nearly_user")) || null;
    } catch {
      return null;
    }
  });

  const login = (username, password) => {
    const account = DEMO_ACCOUNTS.find(
      (item) =>
        item.username === username.trim().toLowerCase() &&
        item.password === password
    );

    if (!account) {
      return {
        success: false,
        message: "Incorrect username or password. Please try again.",
      };
    }

    const session = {
      username: account.username,
      role: account.role,
      name: account.name,
    };

    localStorage.setItem("nearly_user", JSON.stringify(session));
    setUser(session);

    return {
      success: true,
      role: account.role,
    };
  };

  const logout = () => {
    localStorage.removeItem("nearly_user");
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);

  if (!context) {
    throw new Error("useAuth must be used inside AuthProvider");
  }

  return context;
}
