"use client";

import React, { useState, useEffect } from "react";
import { useAuth } from "@/context/AuthContext";
import { api } from "@/lib/api";
import { X, QrCode, CheckCircle2, Loader2, Sparkles, ShieldCheck } from "lucide-react";
import BrandLogo from "@/components/BrandLogo";

export default function PayOSModal() {
  const { payOSModalOpen, closePayOSModal, token, refreshAccount } = useAuth();
  const [selectedPackage, setSelectedPackage] = useState<string>("pkg_50k");
  const [loading, setLoading] = useState<boolean>(false);
  const [orderData, setOrderData] = useState<{
    order_id: string;
    qr_code: string;
    checkout_url: string;
    amount: number;
  } | null>(null);
  const [paymentSuccess, setPaymentSuccess] = useState<boolean>(false);

  // Polling for payment status
  useEffect(() => {
    if (!orderData || paymentSuccess || !token) return;

    const interval = setInterval(async () => {
      try {
        const res = await api.checkPaymentStatus(orderData.order_id, token);
        if (res.status === "PAID") {
          setPaymentSuccess(true);
          await refreshAccount();
        }
      } catch (err) {
        // ignore polling error
      }
    }, 3000);

    return () => clearInterval(interval);
  }, [orderData, paymentSuccess, token, refreshAccount]);

  if (!payOSModalOpen) return null;

  const handleCreateOrder = async (pkgId: string) => {
    if (!token) return;
    setSelectedPackage(pkgId);
    setLoading(true);
    setPaymentSuccess(false);
    try {
      const data = await api.createPaymentOrder(pkgId, token);
      setOrderData(data);
    } catch (err: any) {
      alert(err.message || "Không thể tạo đơn thanh toán");
    } finally {
      setLoading(false);
    }
  };

  const handleClose = () => {
    setOrderData(null);
    setPaymentSuccess(false);
    closePayOSModal();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-background/85 backdrop-blur-md">
      <div className="relative w-full max-w-lg max-h-[90vh] overflow-y-auto rounded-3xl bg-evergreen-dark border border-line p-7 shadow-2xl">
        {/* Close Button */}
        <button
          onClick={handleClose}
          className="absolute top-5 right-5 text-muted hover:text-cream transition-colors p-1"
        >
          <X className="h-5 w-5" />
        </button>

        <div className="mb-6 flex items-center justify-between border-b border-line pb-4">
          <BrandLogo size="sm" showWordmark={true} showVersion={false} />
          <span className="font-mono text-[10px] text-lime uppercase tracking-widest bg-lime/10 px-2.5 py-1 rounded-full border border-lime/20">
            VietQR PayOS
          </span>
        </div>

        {paymentSuccess ? (
          <div className="flex flex-col items-center justify-center py-8 text-center">
            <div className="flex h-14 w-14 items-center justify-center rounded-full bg-lime/10 text-lime border border-lime/30 mb-4">
              <CheckCircle2 className="h-8 w-8" />
            </div>
            <h4 className="font-sans text-lg font-bold text-cream mb-2">Thanh Toán Hoàn Tất!</h4>
            <p className="font-mono text-xs text-muted max-w-xs mb-6">
              Phút đã được nạp thành công vào tài khoản của bạn.
            </p>
            <button
              onClick={handleClose}
              className="rounded-full bg-lime hover:bg-lime-hover px-6 py-2.5 text-xs font-mono font-bold uppercase tracking-wider text-background transition-all"
            >
              Hoàn tất & Tiếp tục
            </button>
          </div>
        ) : orderData ? (
          <div className="space-y-5">
            {/* High-contrast paper canvas for QR code */}
            <div className="flex flex-col items-center justify-center rounded-2xl bg-cream p-5 text-evergreen-dark shadow-inner">
              <div className="relative h-60 w-60">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={orderData.qr_code}
                  alt="VietQR Code"
                  className="h-full w-full object-contain"
                />
              </div>
              <div className="mt-3 text-center">
                <span className="font-mono text-[10px] uppercase tracking-widest text-muted-dark">
                  SỐ TIỀN THANH TOÁN
                </span>
                <div className="text-xl font-mono font-extrabold text-evergreen-dark">
                  {orderData.amount.toLocaleString("vi-VN")} đ
                </div>
              </div>
            </div>

            <div className="flex items-center justify-center gap-2 font-mono text-xs text-lime">
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              <span>ĐANG CHỜ TÍN HIỆU NGÂN HÀNG...</span>
            </div>

            <div className="flex gap-3">
              <button
                onClick={() => setOrderData(null)}
                className="flex-1 rounded-full bg-evergreen hover:bg-evergreen-light py-2.5 font-mono text-xs uppercase tracking-wider text-cream border border-line transition-colors"
              >
                Chọn Gói Khác
              </button>
              <a
                href={orderData.checkout_url}
                target="_blank"
                rel="noreferrer"
                className="flex-1 text-center rounded-full bg-lime hover:bg-lime-hover py-2.5 font-mono text-xs font-bold uppercase tracking-wider text-background transition-colors"
              >
                Mở Cổng PayOS
              </a>
            </div>
          </div>
        ) : (
          <div className="space-y-4">
            <p className="font-mono text-[11px] text-muted text-center">
              1 CREDIT = 1 PHÚT video · làm tròn lên (tối thiểu 1 phút)
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5">
              <div
                onClick={() => setSelectedPackage("pkg_50k")}
                className={`cursor-pointer rounded-2xl p-4 border transition-all ${
                  selectedPackage === "pkg_50k"
                    ? "bg-evergreen border-lime"
                    : "bg-background border-line hover:border-muted"
                }`}
              >
                <div className="flex items-center justify-between mb-1.5">
                  <span className="font-mono text-[10px] uppercase tracking-widest text-muted">Khám phá</span>
                  {selectedPackage === "pkg_50k" && <span className="h-2 w-2 rounded-full bg-lime" />}
                </div>
                <div className="text-lg font-mono font-bold text-cream mb-1">50.000 đ</div>
                <div className="font-mono text-xs font-bold text-lime mb-1">30 PHÚT</div>
                <p className="font-mono text-[10px] text-muted">~1.667 đ / phút</p>
              </div>

              <div
                onClick={() => setSelectedPackage("pkg_100k")}
                className={`cursor-pointer rounded-2xl p-4 border transition-all relative ${
                  selectedPackage === "pkg_100k"
                    ? "bg-evergreen border-lime"
                    : "bg-background border-line hover:border-muted"
                }`}
              >
                <div className="flex items-center justify-between mb-1.5">
                  <span className="font-mono text-[10px] uppercase tracking-widest text-lime">TIẾT KIỆM</span>
                  {selectedPackage === "pkg_100k" && <span className="h-2 w-2 rounded-full bg-lime" />}
                </div>
                <div className="text-lg font-mono font-bold text-cream mb-1">100.000 đ</div>
                <div className="font-mono text-xs font-bold text-lime mb-1">70 PHÚT</div>
                <p className="font-mono text-[10px] text-muted">~1.429 đ / phút</p>
              </div>

              <div
                onClick={() => setSelectedPackage("pkg_200k")}
                className={`cursor-pointer rounded-2xl p-4 border transition-all ${
                  selectedPackage === "pkg_200k"
                    ? "bg-evergreen border-lime"
                    : "bg-background border-line hover:border-muted"
                }`}
              >
                <div className="flex items-center justify-between mb-1.5">
                  <span className="font-mono text-[10px] uppercase tracking-widest text-muted">Pro</span>
                  {selectedPackage === "pkg_200k" && <span className="h-2 w-2 rounded-full bg-lime" />}
                </div>
                <div className="text-lg font-mono font-bold text-cream mb-1">200.000 đ</div>
                <div className="font-mono text-xs font-bold text-lime mb-1">160 PHÚT</div>
                <p className="font-mono text-[10px] text-muted">1.250 đ / phút</p>
              </div>
            </div>

            <div className="rounded-xl bg-background border border-line p-3 font-mono text-[11px] text-muted flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-lime flex-shrink-0" />
              <span>Phút không hết hạn. Tài khoản mới tặng 10 phút miễn phí.</span>
            </div>

            <button
              onClick={() => handleCreateOrder(selectedPackage)}
              disabled={loading}
              className="w-full flex items-center justify-center gap-2 rounded-full bg-lime hover:bg-lime-hover text-background py-3 font-mono text-xs font-bold uppercase tracking-widest transition-all disabled:opacity-50"
            >
              {loading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  <span>ĐANG KHỞI TẠO VIETQR...</span>
                </>
              ) : (
                <span>TẠO MÃ VIETQR THANH TOÁN</span>
              )}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
