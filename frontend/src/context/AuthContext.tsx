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
  loginWithGoogle: () => void;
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
    if (typeof window !== "undefined" && window.location.hash) {
      const hash = window.location.hash.substring(1);
      const params = new URLSearchParams(hash);
      const accessToken = params.get("access_token");
      if (accessToken) {
        setIsLoading(true);
        window.history.replaceState(null, "", window.location.pathname);
        api.loginWithGoogle(accessToken)
          .then(async (res) => {
            if (res.token) {
              setToken(res.token);
              localStorage.setItem("douyin_account_token", res.token);
              await refreshAccount(res.token);
            }
          })
          .catch((err) => {
            console.error("Google OAuth login error:", err);
          })
          .finally(() => {
            setIsLoading(false);
          });
        return;
      }
    }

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

  const loginWithGoogle = () => {
    const supabaseUrl = "https://riazlpidizinxjaxtgup.supabase.co";
    const redirectUrl = typeof window !== "undefined" ? window.location.origin + window.location.pathname : "https://douyintrans.vercel.app";
    window.location.href = `${supabaseUrl}/auth/v1/authorize?provider=google&redirect_to=${encodeURIComponent(redirectUrl)}`;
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
        loginWithGoogle,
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
