"use client";

import React, { useState } from "react";
import { useAuth } from "@/context/AuthContext";
import {
  X,
  Gift,
  AlertCircle,
  Loader2,
  Eye,
  EyeOff,
  Check,
  Circle,
  CheckCircle2,
} from "lucide-react";
import Link from "next/link";
import BrandLogo from "@/components/BrandLogo";

export default function AuthModal() {
  const {
    authModalOpen,
    authModalTab,
    closeAuthModal,
    openAuthModal,
    login,
    register,
    loginWithGoogle,
  } = useAuth();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [agreeTerms, setAgreeTerms] = useState(false);
  const [emailBlurred, setEmailBlurred] = useState(false);
  const [error, setError] = useState("");
  const [successMsg, setSuccessMsg] = useState("");
  const [submitting, setSubmitting] = useState(false);

  if (!authModalOpen) return null;

  // Validation helpers
  const isValidEmail = (val: string) =>
    /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(val.trim());

  const hasMinLen = password.length >= 6;
  const hasNumber = /\d/.test(password);
  const isConfirmMatch =
    confirmPassword.length > 0 && confirmPassword === password;

  const isEmailExistingError =
    error.toLowerCase().includes("đã được đăng ký") ||
    error.toLowerCase().includes("already exists");

  const resetForm = (tab: "login" | "register") => {
    openAuthModal(tab);
    setError("");
    setSuccessMsg("");
    setConfirmPassword("");
    setEmailBlurred(false);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSuccessMsg("");

    const cleanEmail = email.trim();
    if (!isValidEmail(cleanEmail)) {
      setError("Vui lòng nhập địa chỉ email hợp lệ (ví dụ: name@domain.com).");
      return;
    }

    if (authModalTab === "register") {
      if (!hasMinLen) {
        setError("Mật khẩu phải có tối thiểu 6 ký tự.");
        return;
      }
      if (!hasNumber) {
        setError("Mật khẩu phải chứa ít nhất 1 chữ số (0-9).");
        return;
      }
      if (password !== confirmPassword) {
        setError("Mật khẩu xác nhận không trùng khớp.");
        return;
      }
      if (!agreeTerms) {
        setError(
          "Vui lòng đồng ý với Điều khoản dịch vụ và Chính sách bảo mật để tiếp tục."
        );
        return;
      }
    }

    setSubmitting(true);
    try {
      if (authModalTab === "login") {
        await login(cleanEmail, password);
        setSuccessMsg("Đăng nhập thành công!");
      } else {
        await register(cleanEmail, password);
        setSuccessMsg("Đăng ký thành công! Tặng bạn 1 lượt dịch miễn phí.");
      }
    } catch (err: any) {
      setError(err.message || "Đã xảy ra lỗi, vui lòng thử lại.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-background/80 backdrop-blur-md">
      <div className="relative w-full max-w-md max-h-[90vh] overflow-y-auto rounded-3xl bg-evergreen-dark border border-line p-7 shadow-2xl transition-all">
        {/* Close Button */}
        <button
          onClick={closeAuthModal}
          className="absolute top-5 right-5 text-muted hover:text-cream transition-colors p-1"
          aria-label="Đóng"
        >
          <X className="h-5 w-5" />
        </button>

        {/* Brand Header */}
        <div className="mb-5 flex items-center">
          <BrandLogo size="sm" showWordmark={true} showVersion={false} />
        </div>

        {/* Tab Header */}
        <div className="flex border-b border-line mb-6 pb-2 gap-4">
          <button
            type="button"
            onClick={() => resetForm("login")}
            className={`font-mono text-xs uppercase tracking-widest pb-2 transition-colors border-b-2 ${
              authModalTab === "login"
                ? "border-lime text-lime font-bold"
                : "border-transparent text-muted hover:text-cream"
            }`}
          >
            [01] Đăng Nhập
          </button>
          <button
            type="button"
            onClick={() => resetForm("register")}
            className={`font-mono text-xs uppercase tracking-widest pb-2 transition-colors border-b-2 ${
              authModalTab === "register"
                ? "border-lime text-lime font-bold"
                : "border-transparent text-muted hover:text-cream"
            }`}
          >
            [02] Đăng Ký
          </button>
        </div>

        {/* Gift Banner on Register */}
        {authModalTab === "register" && (
          <div className="mb-5 flex items-center gap-2.5 rounded-2xl bg-lime/10 border border-lime/30 p-3.5 text-xs text-lime">
            <Gift className="h-4 w-4 flex-shrink-0" />
            <span className="font-mono text-[11px] uppercase tracking-wider">
              Tặng ngay 1 clip miễn phí khi tạo tài khoản
            </span>
          </div>
        )}

        {/* Success Alert */}
        {successMsg && (
          <div className="mb-5 flex items-center gap-2 rounded-2xl bg-lime/15 border border-lime/40 p-3.5 text-xs text-lime font-mono">
            <CheckCircle2 className="h-4 w-4 flex-shrink-0" />
            <span>{successMsg}</span>
          </div>
        )}

        {/* Error notification with Smart Switch to Login */}
        {error && (
          <div className="mb-5 flex flex-col gap-1.5 rounded-2xl bg-error-muted border border-error-border p-3.5 text-xs text-error-text font-mono">
            <div className="flex items-start gap-2">
              <AlertCircle className="h-4 w-4 flex-shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
            {isEmailExistingError && (
              <div className="pl-6 pt-1">
                <button
                  type="button"
                  onClick={() => {
                    resetForm("login");
                  }}
                  className="text-lime underline hover:text-lime-hover font-semibold transition-colors"
                >
                  &rarr; Đăng nhập bằng email này ngay
                </button>
              </div>
            )}
          </div>
        )}

        {/* Google OAuth Button */}
        <div className="mb-4">
          <button
            type="button"
            onClick={loginWithGoogle}
            className="w-full flex items-center justify-center gap-3 py-2.5 px-4 rounded-xl bg-surface border border-line hover:border-lime/50 text-cream text-xs font-mono font-medium hover:bg-surface-elevated transition-all shadow-sm"
          >
            <svg className="w-4 h-4" viewBox="0 0 24 24">
              <path
                fill="#4285F4"
                d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
              />
              <path
                fill="#34A853"
                d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
              />
              <path
                fill="#FBBC05"
                d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z"
              />
              <path
                fill="#EA4335"
                d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z"
              />
            </svg>
            <span>Tiếp tục với Google</span>
          </button>

          <div className="flex items-center gap-3 my-4">
            <div className="flex-1 h-px bg-line/60"></div>
            <span className="text-[10px] font-mono text-muted uppercase tracking-wider">
              Hoặc với email
            </span>
            <div className="flex-1 h-px bg-line/60"></div>
          </div>
        </div>

        {/* Form */}
        <form onSubmit={handleSubmit} className="space-y-4">
          {/* Email Field */}
          <div>
            <div className="flex items-center justify-between mb-1.5">
              <label className="block font-mono text-[10px] uppercase tracking-widest text-muted">
                Địa Chỉ Email
              </label>
              {emailBlurred && email.length > 0 && isValidEmail(email) && (
                <span className="text-[10px] text-lime font-mono flex items-center gap-1">
                  <Check className="h-3 w-3" /> Hợp lệ
                </span>
              )}
            </div>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => {
                setEmail(e.target.value);
                if (error) setError("");
              }}
              onBlur={() => setEmailBlurred(true)}
              placeholder="you@example.com"
              className={`w-full rounded-xl bg-background border px-4 py-2.5 text-xs font-mono text-cream placeholder-muted-dark focus:outline-none transition-colors ${
                emailBlurred && email.length > 0 && !isValidEmail(email)
                  ? "border-error focus:border-error"
                  : "border-line focus:border-lime"
              }`}
            />
            {emailBlurred && email.length > 0 && !isValidEmail(email) && (
              <p className="text-[11px] text-error-text font-mono mt-1">
                Vui lòng nhập đúng định dạng email (ví dụ: you@example.com).
              </p>
            )}
          </div>

          {/* Password Field */}
          <div>
            <label className="block font-mono text-[10px] uppercase tracking-widest text-muted mb-1.5">
              {authModalTab === "login" ? "Mật Khẩu" : "Tạo Mật Khẩu"}
            </label>
            <div className="relative">
              <input
                type={showPassword ? "text" : "password"}
                required
                value={password}
                onChange={(e) => {
                  setPassword(e.target.value);
                  if (error) setError("");
                }}
                placeholder="Nhập mật khẩu"
                className="w-full rounded-xl bg-background border border-line pl-4 pr-10 py-2.5 text-xs font-mono text-cream placeholder-muted-dark focus:border-lime focus:outline-none transition-colors"
              />
              <button
                type="button"
                onClick={() => setShowPassword(!showPassword)}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-muted hover:text-cream transition-colors p-1"
                aria-label={showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
              >
                {showPassword ? (
                  <EyeOff className="h-4 w-4" />
                ) : (
                  <Eye className="h-4 w-4" />
                )}
              </button>
            </div>

            {/* Password Requirements Checklist (Register Only) */}
            {authModalTab === "register" && password.length > 0 && (
              <div className="mt-2 space-y-1 rounded-lg bg-background/50 border border-line/60 p-2 text-[10px] font-mono">
                <div
                  className={`flex items-center gap-1.5 ${
                    hasMinLen ? "text-lime" : "text-muted"
                  }`}
                >
                  {hasMinLen ? (
                    <Check className="h-3 w-3" />
                  ) : (
                    <Circle className="h-2.5 w-2.5 text-muted-dark" />
                  )}
                  <span>Tối thiểu 6 ký tự</span>
                </div>
                <div
                  className={`flex items-center gap-1.5 ${
                    hasNumber ? "text-lime" : "text-muted"
                  }`}
                >
                  {hasNumber ? (
                    <Check className="h-3 w-3" />
                  ) : (
                    <Circle className="h-2.5 w-2.5 text-muted-dark" />
                  )}
                  <span>Chứa ít nhất một chữ số (0-9)</span>
                </div>
              </div>
            )}
          </div>

          {/* Confirm Password Field (Register Only) */}
          {authModalTab === "register" && (
            <div>
              <div className="flex items-center justify-between mb-1.5">
                <label className="block font-mono text-[10px] uppercase tracking-widest text-muted">
                  Xác Nhận Mật Khẩu
                </label>
                {confirmPassword.length > 0 && (
                  <span
                    className={`text-[10px] font-mono flex items-center gap-1 ${
                      isConfirmMatch ? "text-lime" : "text-error-text"
                    }`}
                  >
                    {isConfirmMatch ? (
                      <>
                        <Check className="h-3 w-3" /> Khớp mật khẩu
                      </>
                    ) : (
                      "Chưa khớp"
                    )}
                  </span>
                )}
              </div>
              <div className="relative">
                <input
                  type={showConfirmPassword ? "text" : "password"}
                  required
                  value={confirmPassword}
                  onChange={(e) => {
                    setConfirmPassword(e.target.value);
                    if (error) setError("");
                  }}
                  placeholder="Nhập lại mật khẩu"
                  className={`w-full rounded-xl bg-background border pl-4 pr-10 py-2.5 text-xs font-mono text-cream placeholder-muted-dark focus:outline-none transition-colors ${
                    confirmPassword.length > 0 && !isConfirmMatch
                      ? "border-error focus:border-error"
                      : "border-line focus:border-lime"
                  }`}
                />
                <button
                  type="button"
                  onClick={() => setShowConfirmPassword(!showConfirmPassword)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-muted hover:text-cream transition-colors p-1"
                  aria-label={
                    showConfirmPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"
                  }
                >
                  {showConfirmPassword ? (
                    <EyeOff className="h-4 w-4" />
                  ) : (
                    <Eye className="h-4 w-4" />
                  )}
                </button>
              </div>
            </div>
          )}

          {/* Terms & Privacy Checkbox (Register Only) */}
          {authModalTab === "register" && (
            <div className="pt-1">
              <label className="flex items-start gap-2.5 text-xs text-muted cursor-pointer select-none">
                <input
                  type="checkbox"
                  checked={agreeTerms}
                  onChange={(e) => {
                    setAgreeTerms(e.target.checked);
                    if (error) setError("");
                  }}
                  className="mt-0.5 h-3.5 w-3.5 rounded border-line bg-background text-lime focus:ring-lime accent-lime"
                />
                <span className="text-[11px] leading-relaxed">
                  Tôi đồng ý với{" "}
                  <Link
                    href="/terms"
                    target="_blank"
                    className="text-cream underline hover:text-lime transition-colors"
                  >
                    Điều khoản dịch vụ
                  </Link>{" "}
                  và{" "}
                  <Link
                    href="/privacy"
                    target="_blank"
                    className="text-cream underline hover:text-lime transition-colors"
                  >
                    Chính sách bảo mật
                  </Link>
                  .
                </span>
              </label>
            </div>
          )}

          {/* Submit Button */}
          <button
            type="submit"
            disabled={submitting}
            className="w-full mt-5 flex items-center justify-center gap-2 rounded-full bg-lime hover:bg-lime-hover text-background py-3 text-xs font-bold font-mono uppercase tracking-widest transition-all disabled:opacity-50 shadow-md"
          >
            {submitting ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                <span>
                  {authModalTab === "login"
                    ? "ĐANG ĐĂNG NHẬP..."
                    : "ĐANG TẠO TÀI KHOẢN..."}
                </span>
              </>
            ) : authModalTab === "login" ? (
              <span>XÁC NHẬN ĐĂNG NHẬP</span>
            ) : (
              <span>TẠO TÀI KHOẢN &amp; NHẬN 1 CLIP FREE</span>
            )}
          </button>

          {/* Bottom Switcher */}
          <div className="text-center pt-2">
            {authModalTab === "login" ? (
              <p className="text-[11px] text-muted font-mono">
                Chưa có tài khoản?{" "}
                <button
                  type="button"
                  onClick={() => resetForm("register")}
                  className="text-lime underline hover:text-lime-hover font-semibold ml-1"
                >
                  Đăng ký nhận 1 clip miễn phí
                </button>
              </p>
            ) : (
              <p className="text-[11px] text-muted font-mono">
                Đã có tài khoản?{" "}
                <button
                  type="button"
                  onClick={() => resetForm("login")}
                  className="text-cream underline hover:text-lime font-semibold ml-1"
                >
                  Đăng nhập ngay
                </button>
              </p>
            )}
          </div>
        </form>
      </div>
    </div>
  );
}
