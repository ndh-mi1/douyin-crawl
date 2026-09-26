"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { useAuth } from "@/context/AuthContext";
import { api } from "@/lib/api";
import BrandLogo from "@/components/BrandLogo";
import AppOnlyBanner from "@/components/AppOnlyBanner";
import { ChannelItem } from "@/types";
import {
  Folder,
  Plus,
  Trash2,
  Edit2,
  AlertCircle,
  Video,
  Camera,
  Key,
  Eye,
  EyeOff,
  X,
  Film,
  Sparkles,
  Layers,
  CheckCircle2,
  Mic,
  Sliders,
} from "lucide-react";

export default function KenhPage() {
  const { isLoggedIn, isLoading: authLoading, openAuthModal } = useAuth();

  const [channels, setChannels] = useState<ChannelItem[]>([]);
  const [maxChannels, setMaxChannels] = useState(5);
  const [loading, setLoading] = useState(true);

  // Modal State
  const [showModal, setShowModal] = useState(false);
  const [editingChannelId, setEditingChannelId] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [handle, setHandle] = useState("");
  const [voice, setVoice] = useState("vi-VN-NamMinhNeural");
  const [voiceStyle, setVoiceStyle] = useState("default");
  const [subtitlePreset, setSubtitlePreset] = useState("classic_white");
  const [coverTop, setCoverTop] = useState(0.71);
  const [coverBottom, setCoverBottom] = useState(0.84);
  const [geminiKey, setGeminiKey] = useState("");
  const [showGeminiKey, setShowGeminiKey] = useState(false);
  const [avatarFile, setAvatarFile] = useState<File | null>(null);
  const [avatarPreview, setAvatarPreview] = useState<string>("");
  const [saving, setSaving] = useState(false);
  const [modalError, setModalError] = useState("");
  const [uploadingAvatarId, setUploadingAvatarId] = useState<string | null>(null);

  useEffect(() => {
    if (avatarFile) {
      const url = URL.createObjectURL(avatarFile);
      setAvatarPreview(url);
      return () => URL.revokeObjectURL(url);
    } else {
      setAvatarPreview("");
    }
  }, [avatarFile]);

  const loadData = async () => {
    try {
      setLoading(true);
      const res = await api.getChannels();
      setChannels(res.channels || []);
      setMaxChannels(res.max_channels || 5);
    } catch (err) {
      console.error("Failed to load channels:", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (isLoggedIn) {
      loadData();
    }
  }, [isLoggedIn]);

  const openAddModal = () => {
    setEditingChannelId(null);
    setName("");
    setHandle("");
    setVoice("vi-VN-NamMinhNeural");
    setVoiceStyle("default");
    setSubtitlePreset("classic_white");
    setCoverTop(0.71);
    setCoverBottom(0.84);
    setGeminiKey("");
    setAvatarFile(null);
    setAvatarPreview("");
    setModalError("");
    setShowModal(true);
  };

  const openEditModal = (ch: ChannelItem) => {
    setEditingChannelId(ch.id);
    setName(ch.name || ch.label || "");
    setHandle(ch.handle || ch.watermark || "");
    setVoice(ch.voice || "vi-VN-NamMinhNeural");
    setVoiceStyle(ch.voice_style || "default");
    setSubtitlePreset(ch.subtitle_preset || "classic_white");
    setCoverTop(typeof ch.cover_top === "number" ? ch.cover_top : 0.71);
    setCoverBottom(typeof ch.cover_bottom === "number" ? ch.cover_bottom : 0.84);
    setGeminiKey(ch.gemini_api_key || "");
    setAvatarFile(null);
    setAvatarPreview(ch.avatar_url || "");
    setModalError("");
    setShowModal(true);
  };

  const handleAvatarUpload = async (channelId: string, file: File) => {
    try {
      setUploadingAvatarId(channelId);
      await api.uploadChannelAvatar(channelId, file);
      await loadData();
    } catch (err: any) {
      alert(err.message || "Không thể tải lên ảnh đại diện");
    } finally {
      setUploadingAvatarId(null);
    }
  };

  const handleSaveChannel = async (e: React.FormEvent) => {
    e.preventDefault();
    setModalError("");
    if (!name.trim()) {
      setModalError("Vui lòng nhập tên kênh.");
      return;
    }

    setSaving(true);
    try {
      const payload: Partial<ChannelItem> = {
        name: name.trim(),
        handle: handle.trim() ? (handle.trim().startsWith("@") ? handle.trim() : `@${handle.trim()}`) : "",
        watermark: handle.trim() ? (handle.trim().startsWith("@") ? handle.trim() : `@${handle.trim()}`) : `@${name.trim()}`,
        voice,
        voice_style: voiceStyle,
        subtitle_preset: subtitlePreset,
        cover_top: coverTop,
        cover_bottom: coverBottom,
        gemini_api_key: geminiKey.trim(),
      };

      if (editingChannelId) {
        // Edit existing channel
        const res = await fetch(`/api/channels/${editingChannelId}`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          throw new Error(err.detail || "Không thể cập nhật kênh.");
        }
        if (avatarFile) {
          try {
            await api.uploadChannelAvatar(editingChannelId, avatarFile);
          } catch (avErr) {
            console.warn("Avatar upload failed:", avErr);
          }
        }
      } else {
        // Create new channel
        const res = await fetch("/api/channels", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          throw new Error(err.detail || "Không thể tạo kênh mới.");
        }
        const createdData = await res.json();
        const newId = createdData?.id;
        if (avatarFile && newId) {
          try {
            await api.uploadChannelAvatar(newId, avatarFile);
          } catch (avErr) {
            console.warn("Avatar upload failed:", avErr);
          }
        }
      }

      setShowModal(false);
      await loadData();
    } catch (err: any) {
      setModalError(err.message || "Đã xảy ra lỗi khi lưu kênh.");
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteChannel = async (id: string, chName: string) => {
    if (!confirm(`Bạn có chắc muốn xóa kênh "${chName}"? Các video trong kho vẫn được giữ lại.`)) return;
    try {
      await api.deleteChannel(id);
      await loadData();
    } catch (err: any) {
      alert(err.message || "Không thể xóa kênh.");
    }
  };

  if (authLoading) {
    return (
      <div className="mx-auto max-w-xl px-4 py-28 text-center space-y-4">
        <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-evergreen border border-line text-lime mx-auto animate-pulse">
          <Folder className="h-5 w-5 animate-spin" />
        </div>
        <p className="font-mono text-xs text-muted">Đang tải thông tin tài khoản...</p>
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
            Vui lòng đăng nhập để tạo và quản lý các hồ sơ kênh thương hiệu của bạn.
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
            [ HỒ SƠ THƯƠNG HIỆU &amp; PRESET KÊNH ]
          </span>
          <h1 className="text-2xl sm:text-3xl font-black uppercase tracking-tight text-cream font-sans mt-1">
            Quản Lý Kênh
          </h1>
          <p className="font-mono text-xs text-muted mt-1 max-w-2xl">
            Lưu sẵn Avatar, Tên thương hiệu, Giọng đọc, Phụ đề và Vị trí dải mờ che sub. Khi dịch video chỉ cần 1 click là áp dụng ngay toàn bộ preset!
          </p>
        </div>

        <div className="flex items-center gap-3 self-start sm:self-auto">
          <span className="font-mono text-xs text-muted px-3.5 py-1.5 rounded-full bg-evergreen border border-line">
            Đã tạo: <strong className="text-lime">{channels.length}</strong>/{maxChannels} Kênh
          </span>
          <button
            onClick={openAddModal}
            disabled={channels.length >= maxChannels}
            className="inline-flex items-center gap-2 rounded-full bg-lime hover:bg-lime-hover text-background px-5 py-2 font-mono text-xs font-bold uppercase tracking-wider glow-lime glow-lime-hover shadow-md transition-all disabled:opacity-40"
          >
            <Plus className="h-3.5 w-3.5" />
            <span>Thêm Kênh Mới</span>
          </button>
        </div>
      </div>

      {/* Channel Cards Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {channels.map((ch) => {
          const isWarm = ch.voice_style === "warm";
          const isFast = ch.voice_style === "fast";
          const voiceLabel = ch.voice?.includes("HoaiMy") ? "Nữ (Hoài Mỹ)" : "Nam (Nam Minh)";
          const subLabel =
            ch.subtitle_preset === "yellow_box"
              ? "Vàng Hộp Nổi"
              : ch.subtitle_preset === "outline_bold"
              ? "Viền Đậm Trend"
              : ch.subtitle_preset === "minimal_shadow"
              ? "Đổ Bóng Nhẹ"
              : "Trắng Cổ Điển";
          const coverRange = `${Math.round((ch.cover_top ?? 0.71) * 100)}% - ${Math.round((ch.cover_bottom ?? 0.84) * 100)}%`;

          return (
            <div
              key={ch.id}
              className="rounded-3xl card-spotlight p-6 transition-all flex flex-col justify-between space-y-5 border border-line/70 hover:border-lime/40"
            >
              <div className="space-y-4">
                {/* Header card: Avatar + Name + Actions */}
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-center gap-3.5 min-w-0">
                    {/* Avatar circle with quick upload */}
                    <div className="relative group/av flex-shrink-0">
                      <div className="h-14 w-14 rounded-full border-2 border-lime/40 overflow-hidden bg-background flex items-center justify-center shadow-md">
                        {ch.avatar_url || ch.avatar ? (
                          // eslint-disable-next-line @next/next/no-img-element
                          <img
                            src={ch.avatar_url || `/api/channels/${ch.id}/avatar`}
                            alt={ch.name}
                            className="h-full w-full object-cover"
                          />
                        ) : (
                          <div className="font-sans font-black text-lg text-lime uppercase">
                            {ch.name ? ch.name.charAt(0).toUpperCase() : "K"}
                          </div>
                        )}
                      </div>
                      <label
                        className="absolute inset-0 rounded-full bg-background/85 opacity-0 group-hover/av:opacity-100 flex items-center justify-center cursor-pointer transition-opacity border border-lime shadow-inner"
                        title="Đổi ảnh đại diện"
                      >
                        <Camera className="h-4 w-4 text-lime" />
                        <input
                          type="file"
                          accept="image/png,image/jpeg,image/webp"
                          className="hidden"
                          disabled={uploadingAvatarId === ch.id}
                          onChange={(e) => {
                            const file = e.target.files?.[0];
                            if (file) handleAvatarUpload(ch.id, file);
                          }}
                        />
                      </label>
                    </div>

                    <div className="min-w-0">
                      <h3 className="font-sans font-bold text-base text-cream uppercase truncate" title={ch.name}>
                        {ch.name}
                      </h3>
                      <div className="font-mono text-xs text-lime truncate">
                        {ch.handle ? ch.handle : `@${ch.name?.toLowerCase().replace(/\s+/g, "")}`}
                      </div>
                    </div>
                  </div>

                  <div className="flex items-center gap-1 flex-shrink-0">
                    <button
                      onClick={() => openEditModal(ch)}
                      className="p-2 rounded-full text-muted hover:text-cream hover:bg-evergreen transition-colors"
                      title="Chỉnh sửa kênh"
                    >
                      <Edit2 className="h-3.5 w-3.5" />
                    </button>
                    <button
                      onClick={() => handleDeleteChannel(ch.id, ch.name)}
                      className="p-2 rounded-full text-muted hover:text-error hover:bg-error-muted transition-colors"
                      title="Xóa kênh"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>

                {/* Specs Bento Box */}
                <div className="bento-tile font-mono text-xs space-y-2">
                  <div className="flex items-center justify-between text-muted">
                    <span className="flex items-center gap-1.5">
                      <Mic className="h-3 w-3 text-lime" />
                      Giọng đọc:
                    </span>
                    <span className="text-cream font-bold truncate max-w-[150px]">
                      {voiceLabel} {isWarm ? "· Trầm ấm" : isFast ? "· Sôi nổi" : ""}
                    </span>
                  </div>

                  <div className="flex items-center justify-between text-muted">
                    <span className="flex items-center gap-1.5">
                      <Layers className="h-3 w-3 text-lime" />
                      Phụ đề ASS:
                    </span>
                    <span className="text-cream font-bold">{subLabel}</span>
                  </div>

                  <div className="flex items-center justify-between text-muted">
                    <span className="flex items-center gap-1.5">
                      <Sliders className="h-3 w-3 text-lime" />
                      Dải mờ che sub:
                    </span>
                    <span className="text-lime font-bold">{coverRange}</span>
                  </div>

                  <div className="flex items-center justify-between text-muted border-t border-line/40 pt-2">
                    <span className="flex items-center gap-1.5">
                      <Key className="h-3 w-3 text-lime" />
                      Gemini API:
                    </span>
                    <span className={ch.gemini_api_key ? "text-lime font-bold" : "text-muted"}>
                      {ch.gemini_api_key ? "Khóa riêng (BYOK)" : "Mặc định hệ thống"}
                    </span>
                  </div>

                  <div className="flex items-center justify-between text-muted">
                    <span className="flex items-center gap-1.5">
                      <Film className="h-3 w-3 text-lime" />
                      Video trong kho:
                    </span>
                    <span className="text-lime font-bold">
                      {ch.video_count || 0} clip
                    </span>
                  </div>
                </div>
              </div>

              {/* Action Buttons */}
              <div className="pt-2 flex items-center gap-2">
                <Link
                  href={`/dich-le?channel_id=${ch.id}`}
                  className="flex-1 rounded-full bg-lime hover:bg-lime-hover text-background py-2 text-xs font-bold font-mono uppercase text-center glow-lime flex items-center justify-center gap-1.5 transition-all shadow-md"
                >
                  <Video className="h-3.5 w-3.5" />
                  <span>Dịch Cho Kênh</span>
                </Link>

                <Link
                  href={`/kho-video?channel_id=${ch.id}`}
                  className="rounded-full bg-evergreen hover:bg-evergreen-light border border-line text-cream px-3.5 py-2 text-xs font-mono uppercase flex items-center gap-1.5 transition-colors"
                  title="Mở kho video của kênh này"
                >
                  <Folder className="h-3.5 w-3.5 text-lime" />
                  <span>Kho ({ch.video_count || 0})</span>
                </Link>
              </div>
            </div>
          );
        })}

        {channels.length === 0 && !loading && (
          <div className="col-span-full rounded-3xl card-spotlight p-14 text-center text-muted space-y-4 font-mono">
            <Folder className="h-10 w-10 mx-auto text-lime/50" />
            <div className="space-y-1">
              <p className="text-sm font-bold text-cream uppercase tracking-wider">Chưa có kênh nào</p>
              <p className="text-xs text-muted max-w-md mx-auto">
                Hãy tạo kênh đầu tiên để lưu sẵn nhận diện thương hiệu (Avatar, Tên @handle, Giọng đọc, Dải mờ che sub) giúp việc dịch video nhanh gấp 5 lần!
              </p>
            </div>
            <button
              onClick={openAddModal}
              className="inline-flex items-center gap-2 rounded-full bg-lime hover:bg-lime-hover text-background px-6 py-2.5 font-mono text-xs font-bold uppercase tracking-wider glow-lime"
            >
              <Plus className="h-4 w-4" />
              <span>Tạo Kênh Ngay</span>
            </button>
          </div>
        )}
      </div>

      {/* Modal Add/Edit Channel */}
      {showModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-background/85 backdrop-blur-md">
          <div className="relative w-full max-w-lg max-h-[90vh] flex flex-col rounded-3xl card-spotlight border border-line shadow-2xl overflow-hidden">
            {/* Modal Header */}
            <div className="flex items-center justify-between px-7 py-5 border-b border-line/60 flex-shrink-0">
              <h3 className="font-sans text-base font-bold uppercase tracking-tight text-cream flex items-center gap-2">
                <Folder className="h-4 w-4 text-lime" />
                {editingChannelId ? "Chỉnh Sửa Hồ Sơ Kênh" : "Tạo Kênh Mới"}
              </h3>
              <button
                type="button"
                onClick={() => setShowModal(false)}
                className="p-1.5 rounded-full text-muted hover:text-cream hover:bg-evergreen transition-colors"
                title="Đóng cửa sổ"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            {/* Modal Body */}
            <div className="p-7 overflow-y-auto space-y-5 flex-1 custom-scrollbar">
              {modalError && (
                <div className="flex items-center gap-2 rounded-2xl bg-error-muted border border-error-border p-3 font-mono text-xs text-error-text">
                  <AlertCircle className="h-4 w-4 flex-shrink-0" />
                  <span>{modalError}</span>
                </div>
              )}

              <form onSubmit={handleSaveChannel} className="space-y-4">
                {/* Channel Name */}
                <div>
                  <label className="block font-mono text-[10px] uppercase tracking-widest text-muted mb-1.5">
                    Tên Kênh / Nhãn Thương Hiệu *
                  </label>
                  <input
                    type="text"
                    required
                    placeholder="Ví dụ: Review Phim Hay, Ẩm Thực Tứ Xuyên..."
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    className="w-full rounded-2xl bg-background border border-line px-4 py-2.5 font-mono text-xs text-cream focus:border-lime focus:outline-none"
                  />
                </div>

                {/* Handle */}
                <div>
                  <label className="block font-mono text-[10px] uppercase tracking-widest text-muted mb-1.5">
                    Handle Hiển Thị Trên Video (@handle)
                  </label>
                  <input
                    type="text"
                    placeholder="Ví dụ: @reviewphimhay"
                    value={handle}
                    onChange={(e) => setHandle(e.target.value)}
                    className="w-full rounded-2xl bg-background border border-line px-4 py-2.5 font-mono text-xs text-cream focus:border-lime focus:outline-none"
                  />
                  <p className="font-mono text-[10px] text-muted-dark mt-1">
                    Handle này sẽ xuất hiện trên viên thuốc Capsule Badge ở góc trên video.
                  </p>
                </div>

                {/* Avatar */}
                <div>
                  <label className="block font-mono text-[10px] uppercase tracking-widest text-muted mb-1.5">
                    Ảnh Đại Diện Kênh
                  </label>
                  <div className="flex items-center gap-4">
                    {avatarPreview ? (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img
                        src={avatarPreview}
                        alt="Preview"
                        className="h-12 w-12 rounded-full object-cover border border-lime/40"
                      />
                    ) : (
                      <div className="h-12 w-12 rounded-full bg-background border border-line flex items-center justify-center font-bold text-lime">
                        {name ? name.charAt(0).toUpperCase() : "?"}
                      </div>
                    )}
                    <input
                      type="file"
                      accept="image/png,image/jpeg,image/webp"
                      onChange={(e) => setAvatarFile(e.target.files?.[0] || null)}
                      className="w-full rounded-2xl bg-background border border-line px-3 py-2 font-mono text-xs text-muted file:mr-3 file:py-1 file:px-3 file:rounded-full file:border-0 file:font-mono file:text-[10px] file:uppercase file:font-bold file:bg-lime file:text-background hover:file:bg-lime-hover cursor-pointer"
                    />
                  </div>
                </div>

                {/* Voice & Style */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <label className="block font-mono text-[10px] uppercase tracking-widest text-muted mb-1.5">
                      Giọng Đọc Kênh
                    </label>
                    <select
                      value={voice}
                      onChange={(e) => setVoice(e.target.value)}
                      className="w-full rounded-2xl bg-background border border-line px-4 py-2.5 font-mono text-xs text-cream focus:border-lime focus:outline-none"
                    >
                      <option value="vi-VN-NamMinhNeural">Nam Minh (Giọng Nam Chuẩn)</option>
                      <option value="vi-VN-HoaiMyNeural">Hoài Mỹ (Giọng Nữ Truyền Cảm)</option>
                    </select>
                  </div>

                  <div>
                    <label className="block font-mono text-[10px] uppercase tracking-widest text-muted mb-1.5">
                      Phong Cách Đọc
                    </label>
                    <select
                      value={voiceStyle}
                      onChange={(e) => setVoiceStyle(e.target.value)}
                      className="w-full rounded-2xl bg-background border border-line px-4 py-2.5 font-mono text-xs text-cream focus:border-lime focus:outline-none"
                    >
                      <option value="default">Mặc định (Tự nhiên)</option>
                      <option value="warm">Trầm ấm (Kể chuyện / Review)</option>
                      <option value="fast">Nhanh sôi nổi (Shorts / Tin tức)</option>
                    </select>
                  </div>
                </div>

                {/* Subtitle Preset */}
                <div>
                  <label className="block font-mono text-[10px] uppercase tracking-widest text-muted mb-1.5">
                    Phong Cách Phụ Đề ASS
                  </label>
                  <select
                    value={subtitlePreset}
                    onChange={(e) => setSubtitlePreset(e.target.value)}
                    className="w-full rounded-2xl bg-background border border-line px-4 py-2.5 font-mono text-xs text-cream focus:border-lime focus:outline-none"
                  >
                    <option value="classic_white">Trắng Tinh Tế (Cổ điển, dễ đọc nhất)</option>
                    <option value="yellow_box">Vàng Hộp Nổi (TikTok Viral)</option>
                    <option value="outline_bold">Viền Đậm Tương Phản (Rõ nét)</option>
                    <option value="minimal_shadow">Đổ Bóng Nhẹ (Tối giản hiện đại)</option>
                  </select>
                </div>

                {/* Cover blur coords */}
                <div className="rounded-2xl bg-background/60 border border-line p-4 space-y-3">
                  <div className="flex items-center justify-between">
                    <label className="font-mono text-[10px] uppercase tracking-widest text-muted flex items-center gap-1.5">
                      <Sliders className="h-3 w-3 text-lime" />
                      Vị trí dải mờ che sub Trung mặc định
                    </label>
                    <span className="font-mono text-xs text-lime font-bold">
                      {Math.round(coverTop * 100)}% &rarr; {Math.round(coverBottom * 100)}%
                    </span>
                  </div>

                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <span className="font-mono text-[9px] text-muted block mb-1">Mép trên (Top): {Math.round(coverTop * 100)}%</span>
                      <input
                        type="range"
                        min="0.50"
                        max="0.90"
                        step="0.01"
                        value={coverTop}
                        onChange={(e) => {
                          const val = parseFloat(e.target.value);
                          if (val < coverBottom) setCoverTop(val);
                        }}
                        className="w-full accent-lime cursor-pointer"
                      />
                    </div>
                    <div>
                      <span className="font-mono text-[9px] text-muted block mb-1">Mép dưới (Bottom): {Math.round(coverBottom * 100)}%</span>
                      <input
                        type="range"
                        min="0.60"
                        max="0.98"
                        step="0.01"
                        value={coverBottom}
                        onChange={(e) => {
                          const val = parseFloat(e.target.value);
                          if (val > coverTop) setCoverBottom(val);
                        }}
                        className="w-full accent-lime cursor-pointer"
                      />
                    </div>
                  </div>
                  <p className="font-mono text-[10px] text-muted-dark">
                    Phụ đề tiếng Việt sẽ tự động căn chính giữa dải mờ này khi xuất video.
                  </p>
                </div>

                {/* Gemini API Key */}
                <div>
                  <div className="flex items-center justify-between mb-1.5">
                    <label className="font-mono text-[10px] uppercase tracking-widest text-muted flex items-center gap-1.5">
                      <Key className="h-3 w-3 text-lime" />
                      Khóa Gemini API Riêng (Tùy chọn)
                    </label>
                    <a
                      href="https://aistudio.google.com/app/apikey"
                      target="_blank"
                      rel="noreferrer"
                      className="text-[9px] font-mono text-lime hover:underline"
                    >
                      Lấy key miễn phí &rarr;
                    </a>
                  </div>
                  <div className="relative">
                    <input
                      type={showGeminiKey ? "text" : "password"}
                      placeholder="Để trống nếu muốn dùng key mặc định..."
                      value={geminiKey}
                      onChange={(e) => setGeminiKey(e.target.value)}
                      className="w-full rounded-2xl bg-background border border-line pl-4 pr-10 py-2.5 font-mono text-xs text-cream placeholder-muted-dark focus:border-lime focus:outline-none"
                    />
                    <button
                      type="button"
                      onClick={() => setShowGeminiKey(!showGeminiKey)}
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-muted hover:text-cream transition-colors p-1"
                    >
                      {showGeminiKey ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
                    </button>
                  </div>
                </div>

                {/* Form Buttons */}
                <div className="flex gap-3 pt-3 sticky bottom-0 bg-evergreen-dark/95 py-2 -mx-2 px-2 backdrop-blur-sm border-t border-line/40">
                  <button
                    type="button"
                    onClick={() => setShowModal(false)}
                    className="flex-1 rounded-full bg-evergreen hover:bg-evergreen-light py-2.5 font-mono text-xs uppercase tracking-wider text-cream border border-line transition-colors"
                  >
                    Hủy
                  </button>
                  <button
                    type="submit"
                    disabled={saving}
                    className="flex-1 rounded-full bg-lime hover:bg-lime-hover py-2.5 font-mono text-xs font-bold uppercase tracking-wider text-background glow-lime shadow-lg transition-all disabled:opacity-50"
                  >
                    {saving ? "Đang Lưu..." : editingChannelId ? "Cập Nhật Kênh" : "Lưu Kênh"}
                  </button>
                </div>
              </form>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
