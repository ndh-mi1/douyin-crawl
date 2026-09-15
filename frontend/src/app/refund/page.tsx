import React from "react";
import Link from "next/link";
import { ArrowLeft, RefreshCw } from "lucide-react";

export default function RefundPage() {
  return (
    <div className="mx-auto max-w-4xl px-4 sm:px-6 lg:px-8 py-12 space-y-10">
      <div className="space-y-4 border-b border-line pb-8">
        <Link
          href="/"
          className="inline-flex items-center gap-2 font-mono text-xs text-muted hover:text-cream transition-colors"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          <span>Quay lại trang chủ</span>
        </Link>
        <div className="flex items-center gap-3">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-evergreen border border-lime/30 text-lime">
            <RefreshCw className="h-4 w-4" />
          </span>
          <h1 className="text-2xl sm:text-3xl font-black uppercase tracking-tight text-cream font-sans">
            Chính Sách Hoàn Tiền & Bảo Vệ Credit (Refund Policy)
          </h1>
        </div>
        <p className="font-mono text-xs text-muted">
          Cập nhật lần cuối: Ngày 07 tháng 09 năm 2026 &middot; Đảm bảo quyền lợi khách hàng
        </p>
      </div>

      <div className="space-y-8 text-sm text-cream/90 leading-relaxed font-sans">
        {/* Mục 1 */}
        <section className="space-y-3 rounded-2xl bg-card border border-line p-6">
          <h2 className="text-base font-bold uppercase tracking-wider text-lime font-mono">
            1. Cơ Chế Bảo Vệ & Hoàn Trả Credit Tự Động
          </h2>
          <p className="text-muted leading-relaxed">
            Chúng tôi áp dụng cơ chế kỹ thuật <strong className="text-cream">Chỉ Trừ Credit Khi Thành Công (Success-Only Deduction)</strong>:
          </p>
          <ul className="list-disc list-inside space-y-2 text-muted">
            <li>Nếu tác vụ dịch hoặc render video bị gián đoạn, lỗi tải nguồn hoặc gặp sự cố máy chủ, hệ thống <strong className="text-lime">tuyệt đối không trừ credit</strong> của bạn.</li>
            <li>Trong trường hợp đặc biệt credit đã bị trừ nhưng file xuất ra bị lỗi không thể mở được, hệ thống sẽ tự động hoàn trả 01 credit vào tài khoản của bạn ngay khi tiếp nhận phản hồi tra soát.</li>
          </ul>
        </section>

        {/* Mục 2 */}
        <section className="space-y-3 rounded-2xl bg-card border border-line p-6">
          <h2 className="text-base font-bold uppercase tracking-wider text-lime font-mono">
            2. Quy Định Hoàn Tiền Giao Dịch PayOS (VietQR)
          </h2>
          <p className="text-muted leading-relaxed">
            Do bản chất của sản phẩm số (Digital Credits kích hoạt tức thì sau thanh toán), chúng tôi không hỗ trợ hoàn tiền mặt đối với các gói credit đã nạp thành công và đã được sử dụng một phần hoặc toàn bộ.
          </p>
          <div className="bento-tile text-xs text-cream space-y-2 font-mono">
            <div className="text-lime font-bold uppercase">[TRƯỜNG HỢP ĐƯỢC XỬ LÝ HOÀN TIỀN HOẶC CỘNG BÙ]</div>
            <div>&bull; Tài khoản ngân hàng của bạn đã bị trừ tiền nhưng hệ thống chưa ghi nhận credit sau 15 phút do lỗi mạng hoặc độ trễ ngân hàng.</div>
            <div>&bull; Bạn vô tình chuyển khoản lặp lại 2 lần cho cùng một mã đơn hàng.</div>
          </div>
        </section>

        {/* Mục 3 */}
        <section className="space-y-3 rounded-2xl bg-card border border-line p-6">
          <h2 className="text-base font-bold uppercase tracking-wider text-lime font-mono">
            3. Quy Trình & Thời Gian Tiếp Nhận Khiếu Nại
          </h2>
          <p className="text-muted leading-relaxed">
            Để được hỗ trợ tra soát đơn hàng nhanh chóng trong vòng <strong className="text-cream">24 giờ làm việc</strong>, vui lòng cung cấp:
          </p>
          <ul className="list-disc list-inside space-y-2 text-muted">
            <li>Email tài khoản đã đăng ký trên hệ thống.</li>
            <li>Mã đơn hàng PayOS hoặc ảnh chụp biên lai chuyển khoản ngân hàng thành công.</li>
            <li>Gửi thông tin qua các kênh hỗ trợ chính thức được niêm yết ở chân trang web.</li>
          </ul>
        </section>
      </div>
    </div>
  );
}
