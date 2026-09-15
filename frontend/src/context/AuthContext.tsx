"use client";

import React, { createContext, useContext, useEffect, useState } from "react";
import { Account } from "@/types";
import { api } from "@/lib/api";

interface AuthContextType {
  account: Account | null;
  token: string | null;
  isLoggedIn: boolean;
  isLoading: boolean;
  authModalOpen: boolean;
  authModalTab: "login" | "register";
  payOSModalOpen: boolean;
  openAuthModal: (tab?: "login" | "register") => void;
  closeAuthModal: () => void;
  openPayOSModal: () => void;
  closePayOSModal: () => void;
  login: (email: string, pass: string) => Promise<void>;
  register: (email: string, pass: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshAccount: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [account, setAccount] = useState<Account | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [authModalOpen, setAuthModalOpen] = useState<boolean>(false);
  const [authModalTab, setAuthModalTab] = useState<"login" | "register">("login");
  const [payOSModalOpen, setPayOSModalOpen] = useState<boolean>(false);

  const refreshAccount = async (currentToken?: string) => {
    const activeToken = currentToken || token || localStorage.getItem("douyin_account_token") || undefined;
    try {
      const data = await api.getMe(activeToken);
      setAccount(data);
      if (data.token) {
        setToken(data.token);
        localStorage.setItem("douyin_account_token", data.token);
      }
    } catch (err) {
      console.error("Failed to load account:", err);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    const savedToken = localStorage.getItem("douyin_account_token");
    if (savedToken) {
      setToken(savedToken);
    }
    refreshAccount(savedToken || undefined);
  }, []);

  const openAuthModal = (tab: "login" | "register" = "login") => {
    setAuthModalTab(tab);
    setAuthModalOpen(true);
  };

  const closeAuthModal = () => {
    setAuthModalOpen(false);
  };

  const openPayOSModal = () => {
    setPayOSModalOpen(true);
  };

  const closePayOSModal = () => {
    setPayOSModalOpen(false);
  };

  const login = async (email: string, pass: string) => {
    const res = await api.login(email, pass);
    if (res.token) {
      setToken(res.token);
      localStorage.setItem("douyin_account_token", res.token);
      await refreshAccount(res.token);
      closeAuthModal();
    }
  };

  const register = async (email: string, pass: string) => {
    const res = await api.register(email, pass);
    if (res.token) {
      setToken(res.token);
      localStorage.setItem("douyin_account_token", res.token);
      await refreshAccount(res.token);
      closeAuthModal();
    }
  };

  const logout = async () => {
    try {
      await api.logout();
    } catch {
      // ignore
    }
    localStorage.removeItem("douyin_account_token");
    setToken(null);
    setAccount(null);
  };

  const isLoggedIn = Boolean(account && account.email && account.email.trim() !== "");

  return (
    <AuthContext.Provider
      value={{
        account,
        token,
        isLoggedIn,
        isLoading,
        authModalOpen,
        authModalTab,
        payOSModalOpen,
        openAuthModal,
        closeAuthModal,
        openPayOSModal,
        closePayOSModal,
        login,
        register,
        logout,
        refreshAccount,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
}
