"use client";

import React, { useState, useEffect, useMemo } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useAuth } from "@/context/AuthContext";
import { api } from "@/lib/api";
import BrandLogo from "@/components/BrandLogo";
import AppOnlyBanner from "@/components/AppOnlyBanner";
import { ChannelItem, LibraryItem } from "@/types";
import {
  Film,
  Folder,
  Download,
  Image as ImageIcon,
  Copy,
  Check,
  Trash2,
  MoveRight,
  RefreshCw,
  Search,
  Video,
  Layers,
  Sparkles,
  ExternalLink,
  Play,
  Clock,
  CheckCircle2,
  AlertCircle,
  X,
} from "lucide-react";

function KhoVideoContent() {
  const { isLoggedIn, isLoading: authLoading, openAuthModal } = useAuth();
  const searchParams = useSearchParams();
  const initialChannel = searchParams.get("channel_id") || "all";

  const [channels, setChannels] = useState<ChannelItem[]>([]);
  const [library, setLibrary] = useState<LibraryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [activeFilter, setActiveFilter] = useState<string>(initialChannel);
  const [searchQuery, setSearchQuery] = useState("");
  const [copiedId, setCopiedId] = useState<string | null>(null);

  // Move channel modal state
  const [movingItem, setMovingItem] = useState<LibraryItem | null>(null);
  const [targetChannelId, setTargetChannelId] = useState<string>("");
  const [movingLoading, setMovingLoading] = useState(false);

  // Video playback modal / expanded state
  const [playingVideoUrl, setPlayingVideoUrl] = useState<string | null>(null);
  const [playingTitle, setPlayingTitle] = useState<string>("");

  const loadAll = async () => {
    try {
      setLoading(true);
      const chRes = await api.getChannels();
      setChannels(chRes.channels || []);

      const libRes = await api.getLibrary();
      setLibrary(libRes || []);
    } catch (err) {
      console.error("Failed to load library data:", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (isLoggedIn) {
      loadAll();
    }
  }, [isLoggedIn]);

  // Sync initial query param if present
  useEffect(() => {
    const qCid = searchParams.get("channel_id");
    if (qCid) {
      setActiveFilter(qCid);
    }
  }, [searchParams]);

  // Filtered items
  const filteredItems = useMemo(() => {
    let list = library;

    // Filter by channel
    if (activeFilter === "unassigned") {
      list = list.filter((item) => !item.channel_id);
    } else if (activeFilter !== "all" && activeFilter) {
      list = list.filter((item) => item.channel_id === activeFilter);
    }

    // Filter by search query
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase().trim();
      list = list.filter(
        (item) =>
          item.title?.toLowerCase().includes(q) ||
          item.job_id?.toLowerCase().includes(q) ||
          item.channel_name?.toLowerCase().includes(q) ||
          item.douyin_id?.toLowerCase().includes(q)
      );
    }

    return list;
  }, [library, activeFilter, searchQuery]);

  // Channel counts lookup
  const channelCounts = useMemo(() => {
    const map: Record<string, number> = {
      all: library.length,
      unassigned: library.filter((i) => !i.channel_id).length,
    };
    for (const item of library) {
      if (item.channel_id) {
        map[item.channel_id] = (map[item.channel_id] || 0) + 1;
      }
    }
    return map;
  }, [library]);

  const handleCopyCaption = (item: LibraryItem) => {
    const title = item.title || item.filename || "Video Douyin dịch tiếng Việt";
    const chTag = item.channel_name ? `@${item.channel_name.replace(/^@/, "")}` : "";
    const caption = `${title}\n\nTheo dõi kênh ${chTag} để xem thêm nhiều video hay mỗi ngày!\n#shorts #reels #tiktok #trending #douyin #review`;
    navigator.clipboard.writeText(caption);
    setCopiedId(item.job_id);
    setTimeout(() => setCopiedId(null), 2500);
  };

  const handleOpenMoveModal = (item: LibraryItem) => {
    setMovingItem(item);
    setTargetChannelId(item.channel_id || "");
  };

  const handleConfirmMove = async () => {
    if (!movingItem) return;
    setMovingLoading(true);
    try {
      const ch = channels.find((c) => c.id === targetChannelId);
      await api.moveLibraryItem(movingItem.job_id, targetChannelId, ch?.name || "");
      setMovingItem(null);
      await loadAll();
    } catch (err: any) {
      alert(err.message || "Không thể chuyển kênh.");
    } finally {
      setMovingLoading(false);
    }
  };

  const handleDeleteItem = async (item: LibraryItem) => {
    if (!confirm(`Bạn có chắc muốn xóa video này? Thao tác này không thể hoàn tác.`)) return;
    try {
      await api.deleteLibraryItem(item.job_id);
      await loadAll();
    } catch (err: any) {
      alert(err.message || "Không thể xóa video.");
    }
  };

  if (authLoading) {
    return (
      <div className="mx-auto max-w-xl px-4 py-28 text-center space-y-4">
        <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-evergreen border border-line text-lime mx-auto animate-pulse">
          <Film className="h-5 w-5 animate-spin" />
        </div>
        <p className="font-mono text-xs text-muted">Đang tải kho video...</p>
      </div>
    );
  }

  if (!isLoggedIn) {
    return (
      <div className="mx-auto max-w-xl px-4 py-28 text-center space-y-6">
        <div className="flex justify-center">
          <BrandLogo size="lg" showWordmark={true} showVersion={true} />
        </div>
        <div className="space-y-2">
          <span className="font-mono text-[10px] uppercase tracking-widest text-lime">
            [ AUTHENTICATION REQUIRED ]
          </span>
          <h2 className="text-2xl font-black uppercase text-cream font-sans">
            Yêu Cầu Đăng Nhập
          </h2>
          <p className="font-mono text-xs text-muted max-w-md mx-auto">
            Vui lòng đăng nhập để truy cập kho video thành phẩm và tải các đoạn cắt Reels.
          </p>
        </div>
        <div className="flex justify-center gap-3 pt-2">
          <button
            onClick={() => openAuthModal("login")}
            className="rounded-full bg-evergreen hover:bg-evergreen-light border border-line px-6 py-2.5 font-mono text-xs font-bold uppercase tracking-wider text-cream transition-colors"
          >
            Đăng Nhập
          </button>
          <button
            onClick={() => openAuthModal("register")}
            className="rounded-full bg-lime hover:bg-lime-hover text-background px-6 py-2.5 font-mono text-xs font-bold uppercase tracking-wider transition-all"
          >
            Đăng Ký Tài Khoản
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-6xl px-4 py-10 space-y-8">
      <AppOnlyBanner />
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 border-b border-line pb-6">
        <div>
          <span className="font-mono text-[10px] uppercase tracking-widest text-lime flex items-center gap-1.5">
            <Sparkles className="h-3 w-3" />
            [ KHO VIDEO THÀNH PHẨM // REELS HUB ]
          </span>
          <h1 className="text-2xl sm:text-3xl font-black uppercase tracking-tight text-cream font-sans mt-1">
            Kho Video
          </h1>
          <p className="font-mono text-xs text-muted mt-1 max-w-2xl">
            Quản lý tập trung toàn bộ video đã xử lý, xem trước 9:16, tải MP4 sắc nét, tải ảnh bìa và các đoạn cắt Reels 3-90s sẵn sàng xuất bản!
          </p>
        </div>

        <div className="flex items-center gap-3 self-start sm:self-auto">
          <button
            onClick={loadAll}
            className="inline-flex items-center gap-2 rounded-full bg-evergreen hover:bg-evergreen-light border border-line text-cream px-4 py-2 font-mono text-xs uppercase tracking-wider transition-all"
            title="Làm mới danh sách"
          >
            <RefreshCw className={`h-3.5 w-3.5 text-lime ${loading ? "animate-spin" : ""}`} />
            <span>Làm Mới</span>
          </button>

          <Link
            href="/dich-le"
            className="inline-flex items-center gap-2 rounded-full bg-lime hover:bg-lime-hover text-background px-5 py-2 font-mono text-xs font-bold uppercase tracking-wider glow-lime shadow-md transition-all"
          >
            <Video className="h-3.5 w-3.5" />
            <span>+ Dịch Video Mới</span>
          </Link>
        </div>
      </div>

      {/* Filter Tabs & Search Bar */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        {/* Channel Filter Pills */}
        <div className="flex items-center gap-2 overflow-x-auto pb-2 md:pb-0 custom-scrollbar">
          <button
            onClick={() => setActiveFilter("all")}
            className={`rounded-full px-4 py-1.5 font-mono text-xs uppercase tracking-wider transition-all whitespace-nowrap flex items-center gap-1.5 ${
              activeFilter === "all"
                ? "bg-lime text-background font-bold glow-lime"
                : "bg-evergreen-dark hover:bg-evergreen border border-line text-muted hover:text-cream"
            }`}
          >
            <span>Tất Cả</span>
            <span className="text-[10px] opacity-75 font-bold">({channelCounts.all || 0})</span>
          </button>

          {channels.map((ch) => {
            const count = channelCounts[ch.id] || 0;
            const isSelected = activeFilter === ch.id;
            return (
              <button
                key={ch.id}
                onClick={() => setActiveFilter(ch.id)}
                className={`rounded-full px-3.5 py-1.5 font-mono text-xs uppercase tracking-wider transition-all whitespace-nowrap flex items-center gap-2 ${
                  isSelected
                    ? "bg-lime text-background font-bold glow-lime"
                    : "bg-evergreen-dark hover:bg-evergreen border border-line text-muted hover:text-cream"
                }`}
              >
                {ch.avatar_url && (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={ch.avatar_url}
                    alt={ch.name}
                    className="h-3.5 w-3.5 rounded-full object-cover"
                  />
                )}
                <span>{ch.name}</span>
                <span className="text-[10px] opacity-75 font-bold">({count})</span>
              </button>
            );
          })}

          <button
            onClick={() => setActiveFilter("unassigned")}
            className={`rounded-full px-3.5 py-1.5 font-mono text-xs uppercase tracking-wider transition-all whitespace-nowrap flex items-center gap-1.5 ${
              activeFilter === "unassigned"
                ? "bg-lime text-background font-bold glow-lime"
                : "bg-evergreen-dark hover:bg-evergreen border border-line text-muted hover:text-cream"
            }`}
          >
            <span>Chưa Phân Loại</span>
            <span className="text-[10px] opacity-75 font-bold">({channelCounts.unassigned || 0})</span>
          </button>
        </div>

        {/* Search Input */}
        <div className="relative min-w-[240px]">
          <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-muted" />
          <input
            type="text"
            placeholder="Tìm theo tên video..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full rounded-full bg-evergreen-dark border border-line pl-9 pr-4 py-1.5 font-mono text-xs text-cream placeholder-muted-dark focus:border-lime focus:outline-none"
          />
        </div>
      </div>

      {/* Video Gallery Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6">
        {filteredItems.map((item) => {
          const isDone = item.status === "done";
          const isError = item.status === "error";
          const isRunning = item.status === "running" || item.status === "pending";
          const videoUrl = item.output_url || `/api/jobs/${item.job_id}/stream`;
          const hasCover = Boolean(item.cover_ready && item.cover_url);
          const hasParts = Boolean(item.parts && item.parts.length > 0);

          return (
            <div
              key={item.job_id}
              className="rounded-3xl card-spotlight p-5 transition-all flex flex-col justify-between space-y-4 border border-line/70 hover:border-lime/40"
            >
              <div className="space-y-3">
                {/* Status + Channel Header */}
                <div className="flex items-center justify-between font-mono text-xs text-muted">
                  <div className="flex items-center gap-1.5 min-w-0">
                    <span className="truncate max-w-[140px] text-muted-dark">#{item.job_id}</span>
                  </div>

                  <div className="flex items-center gap-2">
                    {isDone && (
                      <span className="inline-flex items-center gap-1 font-mono text-[10px] font-bold text-lime bg-lime/10 border border-lime/30 px-2 py-0.5 rounded-full uppercase">
                        <CheckCircle2 className="h-3 w-3" />
                        Hoàn thành
                      </span>
                    )}
                    {isRunning && (
                      <span className="inline-flex items-center gap-1 font-mono text-[10px] font-bold text-cream bg-evergreen border border-line px-2 py-0.5 rounded-full uppercase animate-pulse">
                        <Clock className="h-3 w-3 text-lime" />
                        Đang xử lý
                      </span>
                    )}
                    {isError && (
                      <span className="inline-flex items-center gap-1 font-mono text-[10px] font-bold text-error-text bg-error-muted border border-error-border px-2 py-0.5 rounded-full uppercase">
                        <AlertCircle className="h-3 w-3" />
                        Lỗi
                      </span>
                    )}
                  </div>
                </div>

                {/* 9:16 Preview Player Container */}
                <div className="relative rounded-2xl overflow-hidden bg-background border border-line/80 aspect-[9/16] max-h-72 w-full flex items-center justify-center shadow-inner group">
                  {isDone ? (
                    <video
                      controls
                      preload="metadata"
                      playsInline
                      poster={item.cover_url || undefined}
                      className="w-full h-full object-contain bg-black/40"
                      src={videoUrl}
                    />
                  ) : (
                    <div className="text-center p-4 space-y-2">
                      {isRunning ? (
                        <>
                          <RefreshCw className="h-6 w-6 text-lime animate-spin mx-auto" />
                          <p className="font-mono text-xs text-muted">Đang render video...</p>
                        </>
                      ) : (
                        <>
                          <AlertCircle className="h-6 w-6 text-error-text mx-auto" />
                          <p className="font-mono text-xs text-error-text">Không thể phát</p>
                        </>
                      )}
                    </div>
                  )}

                  {/* Channel Tag Overlay on top-left of video */}
                  {item.channel_name && (
                    <div className="absolute top-2.5 left-2.5 pointer-events-none">
                      <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-background/85 backdrop-blur-md border border-line font-mono text-[10px] font-bold text-lime shadow-sm">
                        <Folder className="h-3 w-3" />
                        @{item.channel_name}
                      </span>
                    </div>
                  )}
                </div>

                {/* Title and Date */}
                <div className="space-y-1">
                  <h4
                    className="font-sans text-xs font-bold text-cream line-clamp-2 hover:text-lime transition-colors"
                    title={item.title || item.filename || item.job_id}
                  >
                    {item.title || item.filename || `Video #${item.job_id}`}
                  </h4>

                  <div className="flex items-center justify-between font-mono text-[10px] text-muted-dark">
                    <span>
                      {item.created_at
                        ? new Date(item.created_at).toLocaleDateString("vi-VN", {
                            hour: "2-digit",
                            minute: "2-digit",
                            day: "2-digit",
                            month: "2-digit",
                          })
                        : "Vừa xong"}
                    </span>
                    {item.channel_name ? (
                      <span className="text-lime/80 font-bold truncate max-w-[120px]">
                        {item.channel_name}
                      </span>
                    ) : (
                      <span className="text-muted">Chưa phân loại</span>
                    )}
                  </div>
                </div>
              </div>

              {/* Action Buttons Hub */}
              <div className="space-y-2 pt-2 border-t border-line/60">
                <div className="flex items-center gap-2">
                  {/* Download MP4 */}
                  <a
                    href={`/api/jobs/${item.job_id}/download`}
                    className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-full bg-lime hover:bg-lime-hover text-background py-2 font-mono text-xs font-bold uppercase tracking-wider transition-all glow-lime shadow-md"
                  >
                    <Download className="h-3.5 w-3.5" />
                    <span>TẢI MP4</span>
                  </a>

                  {/* Copy Caption */}
                  <button
                    onClick={() => handleCopyCaption(item)}
                    className="rounded-full bg-evergreen hover:bg-evergreen-light border border-line text-cream px-3 py-2 font-mono text-xs uppercase transition-colors flex items-center gap-1.5"
                    title="Copy Caption & Hashtag chuẩn SEO"
                  >
                    {copiedId === item.job_id ? (
                      <>
                        <Check className="h-3.5 w-3.5 text-lime" />
                        <span className="text-lime font-bold">Đã Copy!</span>
                      </>
                    ) : (
                      <>
                        <Copy className="h-3.5 w-3.5 text-lime" />
                        <span>Caption</span>
                      </>
                    )}
                  </button>
                </div>

                {/* Secondary Actions: Thumbnail, Reels parts, Move, Delete */}
                <div className="flex items-center justify-between gap-1.5 pt-1">
                  <div className="flex items-center gap-1.5">
                    {hasCover && (
                      <a
                        href={`/api/jobs/${item.job_id}/cover?download=true`}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 rounded-full bg-evergreen-dark hover:bg-evergreen border border-line px-2.5 py-1 font-mono text-[10px] text-cream transition-colors"
                        title="Tải ảnh bìa"
                      >
                        <ImageIcon className="h-3 w-3 text-lime" />
                        <span>Ảnh bìa</span>
                      </a>
                    )}

                    {hasParts && (
                      <a
                        href={item.parts?.[0]?.url || "#"}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 rounded-full bg-evergreen-dark hover:bg-evergreen border border-line px-2.5 py-1 font-mono text-[10px] text-lime transition-colors"
                        title="Tải các đoạn Reels 9:16 đã băm"
                      >
                        <Layers className="h-3 w-3" />
                        <span>{item.parts?.length} Reels</span>
                      </a>
                    )}
                  </div>

                  <div className="flex items-center gap-1">
                    <button
                      onClick={() => handleOpenMoveModal(item)}
                      className="p-1.5 rounded-full text-muted hover:text-cream hover:bg-evergreen transition-colors"
                      title="Chuyển sang Kênh khác"
                    >
                      <Folder className="h-3.5 w-3.5" />
                    </button>

                    <button
                      onClick={() => handleDeleteItem(item)}
                      className="p-1.5 rounded-full text-muted hover:text-error hover:bg-error-muted transition-colors"
                      title="Xóa video"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              </div>
            </div>
          );
        })}

        {filteredItems.length === 0 && !loading && (
          <div className="col-span-full rounded-3xl card-spotlight p-14 text-center text-muted space-y-4 font-mono">
            <Film className="h-10 w-10 mx-auto text-lime/50" />
            <div className="space-y-1">
              <p className="text-sm font-bold text-cream uppercase tracking-wider">Không tìm thấy video nào</p>
              <p className="text-xs text-muted max-w-md mx-auto">
                {searchQuery
                  ? `Không có kết quả nào khớp với "${searchQuery}". Hãy thử từ khóa khác.`
                  : activeFilter !== "all"
                  ? "Kênh này chưa có video nào. Hãy bấm 'Dịch video mới' để tạo video ngay!"
                  : "Kho video của bạn đang trống. Hãy chuyển sang tab Dịch Link Lẻ để bắt đầu dịch clip Douyin đầu tiên!"}
              </p>
            </div>
            <Link
              href="/dich-le"
              className="inline-flex items-center gap-2 rounded-full bg-lime hover:bg-lime-hover text-background px-6 py-2.5 font-mono text-xs font-bold uppercase tracking-wider glow-lime"
            >
              <Video className="h-4 w-4" />
              <span>Dịch Video Ngay</span>
            </Link>
          </div>
        )}
      </div>

      {/* Move Channel Modal */}
      {movingItem && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-background/85 backdrop-blur-md">
          <div className="relative w-full max-w-md rounded-3xl card-spotlight border border-line shadow-2xl p-6 space-y-5">
            <div className="flex items-center justify-between border-b border-line/60 pb-3">
              <h3 className="font-sans text-sm font-bold uppercase text-cream flex items-center gap-2">
                <Folder className="h-4 w-4 text-lime" />
                Chuyển Kênh Cho Video
              </h3>
              <button
                type="button"
                onClick={() => setMovingItem(null)}
                className="p-1 rounded-full text-muted hover:text-cream"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="space-y-3 font-mono text-xs">
              <p className="text-muted">
                Chọn thư mục kênh bạn muốn chuyển video <strong className="text-cream">#{movingItem.job_id}</strong> vào:
              </p>

              <select
                value={targetChannelId}
                onChange={(e) => setTargetChannelId(e.target.value)}
                className="w-full rounded-2xl bg-background border border-line px-4 py-2.5 text-cream focus:border-lime focus:outline-none"
              >
                <option value="">-- Chưa phân loại (Không gắn kênh) --</option>
                {channels.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} {c.handle ? `(${c.handle})` : ""}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex gap-3 pt-2">
              <button
                type="button"
                onClick={() => setMovingItem(null)}
                className="flex-1 rounded-full bg-evergreen hover:bg-evergreen-light py-2 font-mono text-xs uppercase tracking-wider text-cream border border-line"
              >
                Hủy
              </button>
              <button
                type="button"
                disabled={movingLoading}
                onClick={handleConfirmMove}
                className="flex-1 rounded-full bg-lime hover:bg-lime-hover py-2 font-mono text-xs font-bold uppercase tracking-wider text-background glow-lime disabled:opacity-50"
              >
                {movingLoading ? "Đang chuyển..." : "Xác Nhận"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default function KhoVideoPage() {
  return (
    <React.Suspense
      fallback={
        <div className="mx-auto max-w-xl px-4 py-28 text-center space-y-4">
          <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-evergreen border border-line text-lime mx-auto animate-pulse">
            <Film className="h-5 w-5 animate-spin" />
          </div>
          <p className="font-mono text-xs text-muted">Đang tải kho video...</p>
        </div>
      }
    >
      <KhoVideoContent />
    </React.Suspense>
  );
}
