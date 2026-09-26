"use client";

import React, { useState, useEffect } from "react";
import { useSearchParams } from "next/navigation";
import { useAuth } from "@/context/AuthContext";
import { api } from "@/lib/api";
import SubtitleCoverSlider from "@/components/SubtitleCoverSlider";
import BadgePositionSlider from "@/components/BadgePositionSlider";
import BrandLogo from "@/components/BrandLogo";
import AppOnlyBanner from "@/components/AppOnlyBanner";
import { ChannelItem, JobLiveFields } from "@/types";
import {
  Upload,
  Link as LinkIcon,
  Play,
  Download,
  AlertCircle,
  Loader2,
  Clock,
  CheckCircle2,
  FileVideo,
  Volume2,
  Terminal,
  Sparkles,
  Image as ImageIcon,
  Tag,
  ListOrdered,
  Key,
  Eye,
  EyeOff,
  Check,
  AlertTriangle,
  Folder,
  ChevronDown,
  Trash2,
  X,
  RotateCcw,
  Sliders,
} from "lucide-react";

function DichLeContent() {
  const { isLoggedIn, isLoading: authLoading, account, token, openAuthModal, openPayOSModal, refreshAccount } = useAuth();

  const searchParams = useSearchParams();
  const [channels, setChannels] = useState<ChannelItem[]>([]);
  const [selectedChannelId, setSelectedChannelId] = useState<string>("");

  const [inputMode, setInputMode] = useState<"url" | "file">("url");
  const [douyinUrl, setDouyinUrl] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [filePreviewUrl, setFilePreviewUrl] = useState<string>("");

  // Channel Branding & Watermark state
  const [channelName, setChannelName] = useState("");
  const [channelAvatar, setChannelAvatar] = useState<File | null>(null);
  const [avatarPreviewUrl, setAvatarPreviewUrl] = useState<string>("");
  const [badgeY, setBadgeY] = useState(0.065); // 6.5% from top
  const [badgeX, setBadgeX] = useState(0.5);   // Center (50%)

  const [coverTop, setCoverTop] = useState(0.71);
  const [coverBottom, setCoverBottom] = useState(0.84);
  const [voice, setVoice] = useState("vi-VN-NamMinhNeural");
  const [voiceStyle, setVoiceStyle] = useState("default");
  const [subtitlePreset, setSubtitlePreset] = useState("classic_white");
  const [polishModel, setPolishModel] = useState("gemini-3.6-flash");
  const [customGeminiKey, setCustomGeminiKey] = useState("");
  const [showGeminiKey, setShowGeminiKey] = useState(false);
  const [keyValidating, setKeyValidating] = useState(false);
  const [keyValidationResult, setKeyValidationResult] = useState<{ valid: boolean; message: string } | null>(null);
  const [disclaimerAccepted, setDisclaimerAccepted] = useState(true);

  // Collapsible sections state
  const [showChannelBranding, setShowChannelBranding] = useState(false);
  const [showSubtitleMask, setShowSubtitleMask] = useState(false);
  const [showAdvancedSettings, setShowAdvancedSettings] = useState(false);
  const [isDragging, setIsDragging] = useState(false);

  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [activeJobId, setActiveJobId] = useState<string | null>(null);
  const [jobLive, setJobLive] = useState<JobLiveFields | null>(null);
  const [batchJobs, setBatchJobs] = useState<any[]>([]);

  const applyChannelPreset = (ch: ChannelItem) => {
    setSelectedChannelId(ch.id);
    if (ch.name) setChannelName(ch.handle || `@${ch.name}`);
    if (ch.avatar_url) setAvatarPreviewUrl(ch.avatar_url);
    if (typeof ch.cover_top === "number") setCoverTop(ch.cover_top);
    if (typeof ch.cover_bottom === "number") setCoverBottom(ch.cover_bottom);
    if (ch.voice) setVoice(ch.voice);
    if (ch.voice_style) setVoiceStyle(ch.voice_style);
    if (ch.subtitle_preset) setSubtitlePreset(ch.subtitle_preset);
    if (ch.gemini_api_key) setCustomGeminiKey(ch.gemini_api_key);
  };

  const handleChannelSelect = (cid: string) => {
    if (!cid) {
      setSelectedChannelId("");
      return;
    }
    const found = channels.find((c) => c.id === cid);
    if (found) {
      applyChannelPreset(found);
    }
  };

  // Load channels on mount and check ?channel_id query param
  useEffect(() => {
    api.getChannels().then((res) => {
      const list = res.channels || [];
      setChannels(list);
      const urlCid = searchParams.get("channel_id");
      if (urlCid) {
        const found = list.find((c) => c.id === urlCid);
        if (found) {
          applyChannelPreset(found);
        }
      }
    }).catch((err) => console.warn("Could not load channels in dich-le:", err));
  }, [searchParams]);

  // Count and list detected Douyin URLs
  const detectedUrls = React.useMemo(() => {
    if (!douyinUrl) return [];
    const matches = douyinUrl.match(/https?:\/\/[^\s"'<>]+/gi) || [];
    const valid = matches.filter((u) => /douyin\.com/i.test(u));
    return Array.from(new Set(valid));
  }, [douyinUrl]);

  const detectedUrlsCount = detectedUrls.length;

  const videoCount = React.useMemo(() => {
    if (inputMode === "file") {
      return selectedFile ? 1 : 0;
    }
    if (detectedUrlsCount > 0) {
      return detectedUrlsCount;
    }
    return douyinUrl.trim() ? 1 : 0;
  }, [inputMode, selectedFile, detectedUrlsCount, douyinUrl]);

  const handleRemoveUrl = (urlToRemove: string) => {
    const lines = douyinUrl.split("\n");
    const updated = lines.filter((line) => !line.includes(urlToRemove)).join("\n").trim();
    setDouyinUrl(updated);
  };

  const handleClearAllUrls = () => {
    setDouyinUrl("");
  };

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = () => {
    setIsDragging(false);
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    const file = e.dataTransfer.files?.[0];
    if (file && (file.type.includes("video") || file.name.endsWith(".mp4") || file.name.endsWith(".mov"))) {
      setSelectedFile(file);
    }
  };

  // Load saved setup formula/recipe from localStorage on mount
  useEffect(() => {
    try {
      const savedRecipeStr = localStorage.getItem("douyin_workbench_setup_recipe");
      if (savedRecipeStr) {
        const recipe = JSON.parse(savedRecipeStr);
        if (typeof recipe.channelName === "string") setChannelName(recipe.channelName);
        if (typeof recipe.badgeY === "number") setBadgeY(recipe.badgeY);
        if (typeof recipe.badgeX === "number") setBadgeX(recipe.badgeX);
        if (typeof recipe.coverTop === "number") setCoverTop(recipe.coverTop);
        if (typeof recipe.coverBottom === "number") setCoverBottom(recipe.coverBottom);
        if (typeof recipe.voice === "string") setVoice(recipe.voice);
        if (typeof recipe.voiceStyle === "string") setVoiceStyle(recipe.voiceStyle);
        if (typeof recipe.subtitlePreset === "string") setSubtitlePreset(recipe.subtitlePreset);
        if (typeof recipe.polishModel === "string") setPolishModel(recipe.polishModel);
        if (typeof recipe.customGeminiKey === "string") setCustomGeminiKey(recipe.customGeminiKey);
      }
    } catch (e) {
      console.warn("Could not parse saved setup recipe:", e);
    }
  }, []);

  // Persist setup formula/recipe whenever user changes any setting
  useEffect(() => {
    try {
      const recipe = {
        channelName,
        badgeY,
        badgeX,
        coverTop,
        coverBottom,
        voice,
        voiceStyle,
        subtitlePreset,
        polishModel,
        customGeminiKey,
      };
      localStorage.setItem("douyin_workbench_setup_recipe", JSON.stringify(recipe));
    } catch (e) {
      // Storage quota or private browsing error ignore
    }
  }, [
    channelName,
    badgeY,
    badgeX,
    coverTop,
    coverBottom,
    voice,
    voiceStyle,
    subtitlePreset,
    polishModel,
    customGeminiKey,
  ]);

  // Initialize custom Gemini Key from local storage or user account
  useEffect(() => {
    const savedKey = localStorage.getItem("douyin_custom_gemini_key") || "";
    if (savedKey) {
      setCustomGeminiKey(savedKey);
    } else if (account?.gemini_api_key) {
      setCustomGeminiKey(account.gemini_api_key);
    }
  }, [account?.gemini_api_key]);

  const handleValidateGeminiKey = async () => {
    if (!customGeminiKey.trim()) {
      setKeyValidationResult({ valid: false, message: "Vui lòng nhập khóa API trước khi kiểm tra." });
      return;
    }
    setKeyValidating(true);
    setKeyValidationResult(null);
    try {
      const res = await api.validateGeminiKey(customGeminiKey.trim(), polishModel);
      setKeyValidationResult(res);
      if (res.valid) {
        localStorage.setItem("douyin_custom_gemini_key", customGeminiKey.trim());
        if (token) {
          api.saveAccountGeminiKey(customGeminiKey.trim(), token).catch(() => {});
        }
      }
    } catch (err: any) {
      setKeyValidationResult({ valid: false, message: err.message || "Không thể kiểm tra khóa API." });
    } finally {
      setKeyValidating(false);
    }
  };

  // Clean up avatar preview URL
  useEffect(() => {
    if (channelAvatar) {
      const url = URL.createObjectURL(channelAvatar);
      setAvatarPreviewUrl(url);
      return () => URL.revokeObjectURL(url);
    } else {
      setAvatarPreviewUrl("");
    }
  }, [channelAvatar]);

  // Clean up object URL when file changes
  useEffect(() => {
    if (selectedFile) {
      const url = URL.createObjectURL(selectedFile);
      setFilePreviewUrl(url);
      return () => URL.revokeObjectURL(url);
    } else {
      setFilePreviewUrl("");
    }
  }, [selectedFile]);

  // Poll active job status
  useEffect(() => {
    if (!activeJobId) return;

    const interval = setInterval(async () => {
      try {
        const live = await api.getJobLive(activeJobId);
        setJobLive(live);

        if (live.status === "done" || live.status === "error") {
          clearInterval(interval);
          setSubmitting(false);
          await refreshAccount();
        }
      } catch (err) {
        console.error("Error polling job:", err);
      }
    }, 2500);

    return () => clearInterval(interval);
  }, [activeJobId, refreshAccount]);

  if (authLoading) {
    return (
      <div className="mx-auto max-w-xl px-4 py-28 text-center space-y-4">
        <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-evergreen border border-line text-lime mx-auto animate-pulse">
          <Loader2 className="h-5 w-5 animate-spin text-lime" />
        </div>
        <p className="font-mono text-xs text-muted">Đang kiểm tra tài khoản...</p>
      </div>
    );
  }

  // Access guard if not logged in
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
            Vui lòng đăng nhập hoặc kích hoạt tài khoản mới để bắt đầu sử dụng pipeline (Tặng ngay 1 clip miễn phí).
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
            Đăng Ký Nhận 1 Free
          </button>
        </div>
      </div>
    );
  }

  const handleStartJob = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg("");

    if (!disclaimerAccepted) {
      setErrorMsg("Bạn cần xác nhận đồng ý với tuyên bố miễn trừ trách nhiệm nội dung.");
      return;
    }

    if (inputMode === "url" && !douyinUrl.trim()) {
      setErrorMsg("Vui lòng nhập link video Douyin.");
      return;
    }

    if (inputMode === "file" && !selectedFile) {
      setErrorMsg("Vui lòng chọn file video từ máy tính.");
      return;
    }

    if (account && account.free_remaining <= 0 && account.credits <= 0) {
      setErrorMsg("Tài khoản của bạn đã hết lượt miễn phí và credit. Vui lòng nạp thêm để tiếp tục.");
      openPayOSModal();
      return;
    }

    setSubmitting(true);
    setJobLive(null);

    const formData = new FormData();
    if (inputMode === "url") {
      formData.append("url", douyinUrl.trim());
      formData.append("force", "true");
    } else if (selectedFile) {
      formData.append("video", selectedFile);
    }

    if (selectedChannelId) {
      formData.append("channel_id", selectedChannelId);
    }
    if (channelName.trim()) {
      formData.append("channel_name", channelName.trim());
    }
    if (channelAvatar) {
      formData.append("channel_avatar", channelAvatar);
    }
    formData.append("watermark_pos", `${badgeX.toFixed(3)},${badgeY.toFixed(3)}`);

    formData.append("cover_top", coverTop.toString());
    formData.append("cover_bottom", coverBottom.toString());
    formData.append("voice", voice);
    formData.append("voice_style", voiceStyle);
    formData.append("subtitle_preset", subtitlePreset);
    formData.append("gemini_model", polishModel);
    if (customGeminiKey.trim()) {
      formData.append("gemini_api_key", customGeminiKey.trim());
      localStorage.setItem("douyin_custom_gemini_key", customGeminiKey.trim());
    }
    formData.append("pause_for_review", "false");
    formData.append("disclaimer_accepted", "true");
    if (token) {
      formData.append("account_token", token);
    }

    try {
      const res: any = await api.startJob(formData, token || "");
      if (res.job_id) {
        setActiveJobId(res.job_id);
      }
      if (res.jobs && Array.isArray(res.jobs)) {
        setBatchJobs(res.jobs);
      } else {
        setBatchJobs([]);
      }
    } catch (err: any) {
      let msg = err.message || "Không thể khởi tạo tiến trình dịch.";
      if (msg === "Failed to fetch") {
        msg = "Không thể kết nối đến máy chủ xử lý (Backend đang khởi động hoặc mạng gián đoạn). Vui lòng thử lại sau vài giây.";
      }
      setErrorMsg(msg);
      setSubmitting(false);
    }
  };

  const freeRemaining = account?.free_remaining || 0;
  const currentCredits = account?.credits || 0;
  const totalAvailable = freeRemaining + currentCredits;

  const freeUsed = Math.min(freeRemaining, videoCount);
  const creditsToUse = Math.max(0, videoCount - freeRemaining);
  const balanceAfter = Math.max(0, currentCredits - creditsToUse);

  const getPipelineSteps = (live: JobLiveFields | null) => {
    const steps = [
      { id: "download", label: "01 · Tải video nguồn" },
      { id: "whisper", label: "02 · Nhận diện lời thoại" },
      { id: "translate", label: "03 · Dịch & trau chuốt" },
      { id: "tts", label: "04 · Lồng tiếng Việt" },
      { id: "render", label: "05 · Render video & phụ đề" },
      { id: "done", label: "06 · Hoàn tất xuất bản" },
    ];

    if (!live) return { steps, currentIdx: 0, percent: 0 };

    let currentIdx = 0;
    let percent = 10;

    if (live.status === "queued") {
      currentIdx = 0;
      percent = 10;
    } else if (live.status === "running") {
      const stepStr = (live.step || "").toLowerCase();
      if (stepStr.includes("tải") || stepStr.includes("download") || stepStr.includes("ingest")) {
        currentIdx = 0;
        percent = 20;
      } else if (stepStr.includes("whisper") || stepStr.includes("nhận diện") || stepStr.includes("giọng nói")) {
        currentIdx = 1;
        percent = 38;
      } else if (stepStr.includes("dịch") || stepStr.includes("translate") || stepStr.includes("biên tập")) {
        currentIdx = 2;
        percent = 56;
      } else if (stepStr.includes("tts") || stepStr.includes("lồng tiếng") || stepStr.includes("giọng đọc")) {
        currentIdx = 3;
        percent = 74;
      } else if (stepStr.includes("render") || stepStr.includes("ghép") || stepStr.includes("phụ đề") || stepStr.includes("publish") || stepStr.includes("reels")) {
        currentIdx = 4;
        percent = 88;
      } else {
        currentIdx = 1;
        percent = 40;
      }
    } else if (live.status === "done") {
      currentIdx = 5;
      percent = 100;
    } else if (live.status === "error") {
      currentIdx = -1;
      percent = 0;
    }

    return { steps, currentIdx, percent };
  };

  return (
    <div className="mx-auto max-w-5xl px-4 py-8 space-y-8 pb-32">
      {/* 1. WORKSPACE HERO & HEADER */}
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 border-b border-line pb-6">
        <div className="space-y-2">
          <div className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-widest text-lime font-semibold">
            <span className="h-1.5 w-1.5 rounded-full bg-lime shadow-[0_0_6px_#C5F26E]" />
            <span>WORKBENCH &middot; DOUYINTRANS 2.0</span>
          </div>
          <h1 className="text-2xl sm:text-4xl font-black uppercase tracking-tight text-cream font-sans">
            Dịch &amp; Lồng Tiếng Video
          </h1>
          <p className="font-sans text-xs sm:text-sm text-muted max-w-2xl leading-relaxed">
            Dán link Douyin hoặc tải video lên. Hệ thống sẽ tự động dịch, lồng tiếng và tạo phụ đề tiếng Việt.
          </p>
          {/* Mini Workflow Indicator */}
          <div className="flex items-center gap-2 pt-1 font-mono text-[11px] text-muted-dark">
            <span className="text-lime font-semibold">① Video</span>
            <span>&rarr;</span>
            <span className="text-cream font-medium">② Tùy chỉnh</span>
            <span>&rarr;</span>
            <span>③ Xử lý</span>
            <span>&rarr;</span>
            <span>④ Kết quả</span>
          </div>
        </div>

        {/* Balance Badge */}
        <div className="flex items-center gap-3 bg-card border border-line px-4 py-2.5 rounded-2xl self-start md:self-auto shadow-sm">
          <div className="text-right font-mono">
            <div className="text-[9px] uppercase tracking-widest text-muted">SỐ DƯ KHẢ DỤNG</div>
            <div className="text-xs font-bold text-lime flex items-center gap-1.5 justify-end">
              <span>{totalAvailable} PHÚT</span>
            </div>
          </div>
          <button
            onClick={openPayOSModal}
            className="rounded-full bg-lime hover:bg-lime-hover text-background px-3 py-1 font-mono text-[11px] font-bold uppercase tracking-wider glow-lime transition-all"
          >
            + NẠP
          </button>
        </div>
      </div>

      {/* App-only notice */}
      <AppOnlyBanner />

      {/* Error alert */}
      {errorMsg && (
        <div className="flex items-center justify-between gap-3 rounded-2xl bg-error-muted border border-error-border p-4 font-mono text-xs text-error-text">
          <div className="flex items-center gap-2.5">
            <AlertCircle className="h-4 w-4 flex-shrink-0" />
            <span>{errorMsg}</span>
          </div>
          <button
            type="button"
            onClick={() => setErrorMsg("")}
            className="text-error-text hover:text-white p-1"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      )}

      {/* Form */}
      <form onSubmit={handleStartJob} className="space-y-8">
        {/* CARD 01 // VIDEO NGUỒN (MOST PROMINENT CARD) */}
        <div className="rounded-3xl card-spotlight p-6 sm:p-8 space-y-6 border-lime/30 shadow-[0_0_30px_rgba(197,242,110,0.06)]">
          <div className="flex flex-wrap items-center justify-between border-b border-line/60 pb-4 gap-3">
            <div>
              <div className="flex items-center gap-2 font-mono text-xs uppercase tracking-widest text-lime font-bold">
                <span>01 &middot;</span>
                <span>VIDEO NGUỒN</span>
              </div>
              <p className="text-xs text-muted font-sans mt-0.5">
                Nhập đường dẫn chia sẻ Douyin hoặc tải video trực tiếp từ máy tính.
              </p>
            </div>

            {/* Switch Mode Pills */}
            <div className="flex rounded-full bg-background p-1 border border-line">
              <button
                type="button"
                onClick={() => setInputMode("url")}
                className={`flex items-center gap-2 px-4 py-1.5 font-mono text-xs uppercase tracking-wider rounded-full transition-all ${
                  inputMode === "url"
                    ? "bg-evergreen text-lime font-bold border border-lime/30 shadow-[0_0_8px_rgba(197,242,110,0.15)]"
                    : "text-muted hover:text-cream"
                }`}
              >
                <LinkIcon className="h-3.5 w-3.5" />
                Dán Link
              </button>
              <button
                type="button"
                onClick={() => setInputMode("file")}
                className={`flex items-center gap-2 px-4 py-1.5 font-mono text-xs uppercase tracking-wider rounded-full transition-all ${
                  inputMode === "file"
                    ? "bg-evergreen text-lime font-bold border border-lime/30 shadow-[0_0_8px_rgba(197,242,110,0.15)]"
                    : "text-muted hover:text-cream"
                }`}
              >
                <Upload className="h-3.5 w-3.5" />
                Upload MP4
              </button>
            </div>
          </div>

          {inputMode === "url" ? (
            <div className="space-y-4">
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <label className="block font-sans font-medium text-xs text-cream">
                    Dán link Douyin vào đây...
                  </label>
                  <span className="font-mono text-xs text-lime bg-lime/10 px-2.5 py-0.5 rounded-full border border-lime/20 font-semibold">
                    {detectedUrlsCount} / 5 video
                  </span>
                </div>
                <textarea
                  rows={4}
                  placeholder="https://www.douyin.com/video/... hoặc dán đoạn văn bản chia sẻ từ app Douyin"
                  value={douyinUrl}
                  onChange={(e) => setDouyinUrl(e.target.value)}
                  className="w-full rounded-2xl bg-background border border-line/80 px-4 py-3 font-mono text-xs text-cream placeholder-muted-dark focus:border-lime focus:outline-none resize-y min-h-[110px] leading-relaxed shadow-inner"
                />
                <div className="flex items-center justify-between pt-0.5">
                  <p className="font-sans text-xs text-muted">
                    Bạn có thể dán nhiều link, mỗi link một dòng (hỗ trợ tối đa 5 video mỗi lượt).
                  </p>
                  {detectedUrls.length > 1 && (
                    <button
                      type="button"
                      onClick={handleClearAllUrls}
                      className="font-mono text-xs text-error-text hover:underline flex items-center gap-1"
                    >
                      <Trash2 className="h-3 w-3" />
                      Xóa tất cả
                    </button>
                  )}
                </div>
              </div>

              {/* Detected Video Preview List */}
              {detectedUrls.length > 0 && (
                <div className="rounded-2xl bg-background/80 border border-line p-4 space-y-3">
                  <div className="flex items-center justify-between border-b border-line/50 pb-2">
                    <span className="font-mono text-[11px] uppercase tracking-wider text-muted font-semibold">
                      DANH SÁCH VIDEO SẴN SÀNG ({detectedUrls.length}):
                    </span>
                    <span className="font-mono text-[10px] text-lime">
                      Xử lý tuần tự 1 luồng
                    </span>
                  </div>
                  <div className="space-y-2 max-h-48 overflow-y-auto pr-1">
                    {detectedUrls.map((url, idx) => (
                      <div
                        key={idx}
                        className="flex items-center justify-between gap-3 p-2.5 rounded-xl bg-card border border-line text-xs font-mono"
                      >
                        <div className="flex items-center gap-2.5 truncate min-w-0">
                          <span className="h-5 w-5 rounded-md bg-evergreen text-lime flex items-center justify-center text-[10px] font-bold shrink-0">
                            {idx + 1}
                          </span>
                          <span className="text-cream truncate" title={url}>
                            {url}
                          </span>
                        </div>
                        <div className="flex items-center gap-2.5 shrink-0">
                          <span className="flex items-center gap-1 text-[10px] text-lime font-medium">
                            <span className="h-1.5 w-1.5 rounded-full bg-lime" />
                            Sẵn sàng
                          </span>
                          <button
                            type="button"
                            onClick={() => handleRemoveUrl(url)}
                            className="text-muted hover:text-error-text transition-colors p-1"
                            title="Xóa link này"
                          >
                            <X className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ) : (
            <div className="space-y-4">
              <div
                onDragOver={handleDragOver}
                onDragLeave={handleDragLeave}
                onDrop={handleDrop}
                className={`border-2 border-dashed rounded-3xl p-8 sm:p-12 text-center transition-all cursor-pointer flex flex-col items-center justify-center gap-3 ${
                  isDragging
                    ? "border-lime bg-lime/10"
                    : selectedFile
                    ? "border-line bg-card/60"
                    : "border-line/80 hover:border-lime/50 bg-background/50"
                }`}
                onClick={() => document.getElementById("file-upload-input")?.click()}
              >
                <input
                  id="file-upload-input"
                  type="file"
                  accept="video/mp4,video/quicktime"
                  onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
                  className="hidden"
                />
                <div className="h-12 w-12 rounded-2xl bg-evergreen border border-lime/30 text-lime flex items-center justify-center shadow-[0_0_15px_rgba(197,242,110,0.15)]">
                  <Upload className="h-6 w-6" />
                </div>
                <div className="space-y-1">
                  <div className="font-sans font-bold text-sm text-cream">
                    Kéo thả video vào đây hoặc{" "}
                    <span className="text-lime underline decoration-lime/50 underline-offset-4">
                      Chọn file MP4
                    </span>
                  </div>
                  <p className="font-mono text-xs text-muted">
                    Hỗ trợ định dạng MP4 hoặc MOV (Thời lượng tối đa 180 giây)
                  </p>
                </div>
              </div>

              {/* Selected File Card */}
              {selectedFile && (
                <div className="flex items-center justify-between p-4 rounded-2xl bg-background border border-line">
                  <div className="flex items-center gap-3 min-w-0">
                    <FileVideo className="h-5 w-5 text-lime shrink-0" />
                    <div className="truncate">
                      <div className="font-mono text-xs font-bold text-cream truncate">
                        {selectedFile.name}
                      </div>
                      <div className="font-mono text-[11px] text-muted">
                        {(selectedFile.size / 1024 / 1024).toFixed(2)} MB &middot; Sẵn sàng xử lý
                      </div>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => setSelectedFile(null)}
                    className="p-1.5 text-muted hover:text-error-text transition-colors rounded-lg"
                    title="Gỡ file"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>
              )}
            </div>
          )}
        </div>

        {/* CARD 02 // TÙY CHỈNH VIDEO (3 CORE SETTINGS IN SEGMENTED PILLS) */}
        <div className="rounded-3xl card-spotlight p-6 sm:p-8 space-y-6">
          <div className="border-b border-line/60 pb-4">
            <div className="flex items-center gap-2 font-mono text-xs uppercase tracking-widest text-lime font-bold">
              <span>02 &middot;</span>
              <span>TÙY CHỈNH VIDEO</span>
            </div>
            <p className="text-xs text-muted font-sans mt-0.5">
              3 lựa chọn cơ bản để xuất bản video tự nhiên và chuẩn phong cách.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            {/* Setting 1: Giọng đọc */}
            <div className="space-y-2.5">
              <label className="block font-sans font-bold text-xs uppercase text-cream tracking-wide">
                Giọng Đọc AI
              </label>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => setVoice("vi-VN-NamMinhNeural")}
                  className={`p-3 rounded-2xl border text-left font-mono transition-all ${
                    voice === "vi-VN-NamMinhNeural"
                      ? "bg-evergreen text-lime border-lime font-bold shadow-[0_0_12px_rgba(197,242,110,0.2)]"
                      : "bg-background border-line text-muted hover:text-cream"
                  }`}
                >
                  <div className="text-xs font-bold font-sans text-cream">Nam Minh</div>
                  <div className="text-[10px] text-muted-dark mt-0.5">Nam phổ thông</div>
                </button>
                <button
                  type="button"
                  onClick={() => setVoice("vi-VN-HoaiMyNeural")}
                  className={`p-3 rounded-2xl border text-left font-mono transition-all ${
                    voice === "vi-VN-HoaiMyNeural"
                      ? "bg-evergreen text-lime border-lime font-bold shadow-[0_0_12px_rgba(197,242,110,0.2)]"
                      : "bg-background border-line text-muted hover:text-cream"
                  }`}
                >
                  <div className="text-xs font-bold font-sans text-cream">Hoài Mỹ</div>
                  <div className="text-[10px] text-muted-dark mt-0.5">Nữ truyền cảm</div>
                </button>
              </div>
            </div>

            {/* Setting 2: Phong cách đọc */}
            <div className="space-y-2.5">
              <label className="block font-sans font-bold text-xs uppercase text-cream tracking-wide">
                Phong Cách Đọc
              </label>
              <div className="grid grid-cols-3 gap-1.5">
                {[
                  { id: "default", label: "Tự nhiên" },
                  { id: "warm", label: "Trầm ấm" },
                  { id: "fast", label: "Nhanh" },
                ].map((s) => (
                  <button
                    key={s.id}
                    type="button"
                    onClick={() => setVoiceStyle(s.id)}
                    className={`py-3 px-2 rounded-2xl border text-center font-mono text-xs transition-all ${
                      voiceStyle === s.id
                        ? "bg-evergreen text-lime border-lime font-bold shadow-[0_0_12px_rgba(197,242,110,0.15)]"
                        : "bg-background border-line text-muted hover:text-cream"
                    }`}
                  >
                    {s.label}
                  </button>
                ))}
              </div>
            </div>

            {/* Setting 3: Phong cách phụ đề */}
            <div className="space-y-2.5">
              <label className="block font-sans font-bold text-xs uppercase text-cream tracking-wide">
                Phong Cách Phụ Đề
              </label>
              <div className="grid grid-cols-3 gap-1.5">
                {[
                  { id: "classic_white", label: "Trắng" },
                  { id: "tiktok_yellow", label: "Vàng" },
                  { id: "karaoke_highlight", label: "Karaoke" },
                ].map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => setSubtitlePreset(p.id)}
                    className={`py-3 px-2 rounded-2xl border text-center font-mono text-xs transition-all ${
                      subtitlePreset === p.id
                        ? "bg-evergreen text-lime border-lime font-bold shadow-[0_0_12px_rgba(197,242,110,0.15)]"
                        : "bg-background border-line text-muted hover:text-cream"
                    }`}
                  >
                    {p.label}
                  </button>
                ))}
              </div>
            </div>
          </div>

          {/* 3 COLLAPSIBLE EXTENSIONS */}
          <div className="space-y-3 pt-4 border-t border-line/50">
            {/* Collapsible 1: Thương hiệu / Huy hiệu kênh */}
            <div className="rounded-2xl border border-line bg-background/50 overflow-hidden transition-all">
              <button
                type="button"
                onClick={() => setShowChannelBranding(!showChannelBranding)}
                className="w-full flex items-center justify-between p-4 text-left font-mono text-xs hover:bg-card/40 transition-colors"
              >
                <span className="font-bold text-cream flex items-center gap-2">
                  <Tag className="h-4 w-4 text-lime" />
                  <span>
                    {showChannelBranding
                      ? "Thu gọn cài đặt thương hiệu kênh"
                      : "+ Thêm thương hiệu / huy hiệu kênh"}
                  </span>
                </span>
                <ChevronDown
                  className={`h-4 w-4 text-lime transition-transform duration-200 ${
                    showChannelBranding ? "rotate-180" : ""
                  }`}
                />
              </button>

              {showChannelBranding && (
                <div className="p-5 border-t border-line/50 space-y-5 bg-card/40">
                  {/* Saved Channel selector */}
                  <div className="bento-tile space-y-2.5">
                    <div className="flex items-center justify-between">
                      <label className="font-mono text-xs uppercase tracking-wider text-lime font-bold flex items-center gap-1.5">
                        <Folder className="h-4 w-4" />
                        Chọn Kênh Đã Lưu
                      </label>
                      {selectedChannelId && (
                        <button
                          type="button"
                          onClick={() => handleChannelSelect("")}
                          className="font-mono text-[10px] text-muted hover:text-cream uppercase"
                        >
                          [ Bỏ chọn kênh ]
                        </button>
                      )}
                    </div>
                    <select
                      value={selectedChannelId}
                      onChange={(e) => handleChannelSelect(e.target.value)}
                      className="w-full rounded-xl bg-background border border-line px-3 py-2 font-mono text-xs text-cream focus:border-lime focus:outline-none cursor-pointer"
                    >
                      <option value="">-- Tùy chỉnh tự do (Không theo kênh) --</option>
                      {channels.map((ch) => (
                        <option key={ch.id} value={ch.id}>
                          {ch.name} {ch.handle ? `(${ch.handle})` : ""} — {ch.voice?.includes("HoaiMy") ? "Nữ (Hoài Mỹ)" : "Nam (Nam Minh)"}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    <div>
                      <label className="block font-mono text-[10px] uppercase text-muted mb-1">
                        Tên Kênh / Tác Giả
                      </label>
                      <input
                        type="text"
                        placeholder="VD: @ten_kenh hoặc Kênh Tin Tức"
                        value={channelName}
                        onChange={(e) => setChannelName(e.target.value)}
                        className="w-full rounded-xl bg-background border border-line px-3.5 py-2 font-mono text-xs text-cream focus:border-lime focus:outline-none"
                      />
                    </div>
                    <div>
                      <label className="block font-mono text-[10px] uppercase text-muted mb-1">
                        Ảnh Đại Diện Kênh (Avatar Tròn)
                      </label>
                      <div className="flex items-center gap-2.5">
                        <input
                          type="file"
                          accept="image/png,image/jpeg,image/webp"
                          onChange={(e) => setChannelAvatar(e.target.files?.[0] || null)}
                          className="flex-1 rounded-xl bg-background border border-line px-2.5 py-1.5 font-mono text-xs text-muted file:mr-2 file:py-1 file:px-2.5 file:rounded-lg file:border-0 file:font-mono file:text-[10px] file:bg-lime file:text-background cursor-pointer"
                        />
                        {avatarPreviewUrl && (
                          <div className="relative h-9 w-9 rounded-full border border-lime overflow-hidden shrink-0">
                            {/* eslint-disable-next-line @next/next/no-img-element */}
                            <img src={avatarPreviewUrl} alt="Avatar" className="h-full w-full object-cover" />
                          </div>
                        )}
                      </div>
                    </div>
                  </div>

                  {/* Visual Position Editor */}
                  <BadgePositionSlider
                    badgeY={badgeY}
                    badgeX={badgeX}
                    onChangeY={setBadgeY}
                    onChangeX={setBadgeX}
                    videoPreviewUrl={filePreviewUrl}
                    channelName={channelName}
                    avatarPreviewUrl={avatarPreviewUrl}
                  />
                </div>
              )}
            </div>

            {/* Collapsible 2: Vùng che sub gốc */}
            <div className="rounded-2xl border border-line bg-background/50 overflow-hidden transition-all">
              <button
                type="button"
                onClick={() => setShowSubtitleMask(!showSubtitleMask)}
                className="w-full flex items-center justify-between p-4 text-left font-mono text-xs hover:bg-card/40 transition-colors"
              >
                <span className="font-bold text-cream flex items-center gap-2">
                  <Sliders className="h-4 w-4 text-lime" />
                  <span>
                    {showSubtitleMask
                      ? "Thu gọn tùy chỉnh vùng che phụ đề"
                      : "+ Tùy chỉnh vùng che phụ đề gốc"}
                  </span>
                </span>
                <ChevronDown
                  className={`h-4 w-4 text-lime transition-transform duration-200 ${
                    showSubtitleMask ? "rotate-180" : ""
                  }`}
                />
              </button>

              {showSubtitleMask && (
                <div className="p-5 border-t border-line/50 bg-card/40">
                  <SubtitleCoverSlider
                    coverTop={coverTop}
                    coverBottom={coverBottom}
                    onChange={(top, bottom) => {
                      setCoverTop(top);
                      setCoverBottom(bottom);
                    }}
                    videoPreviewUrl={filePreviewUrl}
                  />
                </div>
              )}
            </div>

            {/* Collapsible 3: Tùy chọn nâng cao (AI & API Key) */}
            <div className="rounded-2xl border border-line bg-background/50 overflow-hidden transition-all">
              <button
                type="button"
                onClick={() => setShowAdvancedSettings(!showAdvancedSettings)}
                className="w-full flex items-center justify-between p-4 text-left font-mono text-xs hover:bg-card/40 transition-colors"
              >
                <span className="font-bold text-cream flex items-center gap-2">
                  <Sparkles className="h-4 w-4 text-lime" />
                  <span>
                    {showAdvancedSettings
                      ? "Thu gọn tùy chọn nâng cao"
                      : "⚙ Tùy chọn nâng cao (AI trau chuốt & API Key)"}
                  </span>
                </span>
                <ChevronDown
                  className={`h-4 w-4 text-lime transition-transform duration-200 ${
                    showAdvancedSettings ? "rotate-180" : ""
                  }`}
                />
              </button>

              {showAdvancedSettings && (
                <div className="p-5 border-t border-line/50 space-y-6 bg-card/40">
                  {/* AI Trau chuốt câu từ */}
                  <div className="space-y-3">
                    <div className="flex items-center justify-between">
                      <label className="font-sans font-bold text-xs uppercase text-cream">
                        AI Trau Chuốt Câu Từ
                      </label>
                      <span className="font-mono text-[10px] text-muted">
                        Tối ưu văn phong đời thường &amp; tự nhiên
                      </span>
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      {[
                        { id: "gemini-3.6-flash", name: "Gemini 3.6 Flash", desc: "Chuẩn xác, dịch mượt mà tự nhiên (Mặc định)" },
                        { id: "gemini-3.1-flash-lite", name: "Gemini 3.1 Flash-Lite", desc: "Tốc độ xử lý siêu nhanh, tiết kiệm" },
                      ].map((m) => (
                        <button
                          key={m.id}
                          type="button"
                          onClick={() => setPolishModel(m.id)}
                          className={`p-3 rounded-2xl border text-left font-mono transition-all ${
                            polishModel === m.id
                              ? "bg-evergreen text-lime border-lime font-bold shadow-[0_0_12px_rgba(197,242,110,0.15)]"
                              : "bg-background border-line text-muted hover:text-cream"
                          }`}
                        >
                          <div className="font-sans font-bold text-xs text-cream">{m.name}</div>
                          <div className="text-[10px] text-muted-dark mt-0.5 font-sans">{m.desc}</div>
                        </button>
                      ))}
                    </div>
                  </div>

                  {/* Google Gemini API riêng (BYOK) */}
                  <div className="space-y-3 pt-3 border-t border-line/50">
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-1">
                      <div>
                        <span className="font-sans font-bold text-xs uppercase text-cream flex items-center gap-1.5">
                          <Key className="h-3.5 w-3.5 text-lime" />
                          Google Gemini API Riêng (BYOK)
                        </span>
                        <p className="font-sans text-xs text-muted mt-0.5">
                          Dùng API key riêng để sử dụng quota của bạn thay vì quota dùng chung của server.
                        </p>
                      </div>
                      <a
                        href="https://aistudio.google.com/app/apikey"
                        target="_blank"
                        rel="noreferrer"
                        className="text-lime hover:underline font-mono text-[11px] self-start sm:self-auto"
                      >
                        Lấy API Key &rarr;
                      </a>
                    </div>

                    <div className="flex flex-col sm:flex-row gap-2.5">
                      <div className="relative flex-1">
                        <input
                          type={showGeminiKey ? "text" : "password"}
                          placeholder="AIzaSy..."
                          value={customGeminiKey}
                          onChange={(e) => {
                            setCustomGeminiKey(e.target.value);
                            setKeyValidationResult(null);
                          }}
                          className="w-full rounded-xl bg-background border border-line pl-3.5 pr-10 py-2.5 font-mono text-xs text-cream placeholder-muted-dark focus:border-lime focus:outline-none"
                        />
                        <button
                          type="button"
                          onClick={() => setShowGeminiKey(!showGeminiKey)}
                          className="absolute right-3 top-1/2 -translate-y-1/2 text-muted hover:text-cream p-1"
                        >
                          {showGeminiKey ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
                        </button>
                      </div>
                      <button
                        type="button"
                        onClick={handleValidateGeminiKey}
                        disabled={keyValidating || !customGeminiKey.trim()}
                        className="rounded-xl bg-evergreen hover:bg-evergreen-light border border-line px-4 py-2 font-mono text-xs text-cream disabled:opacity-40 transition-colors"
                      >
                        {keyValidating ? "Đang kiểm tra..." : "Kiểm tra Key"}
                      </button>
                    </div>

                    {keyValidationResult && (
                      <div
                        className={`p-3 rounded-xl font-mono text-xs flex items-center gap-2 ${
                          keyValidationResult.valid
                            ? "bg-lime/10 border border-lime/30 text-lime"
                            : "bg-error-muted border border-error-border text-error-text"
                        }`}
                      >
                        {keyValidationResult.valid ? <Check className="h-4 w-4" /> : <AlertCircle className="h-4 w-4" />}
                        <span>{keyValidationResult.message}</span>
                      </div>
                    )}

                    {customGeminiKey.trim() && (
                      <p className="font-mono text-[11px] text-lime flex items-center gap-1.5">
                        <Check className="h-3.5 w-3.5" />
                        <span>API Key đã được lưu trên trình duyệt của bạn.</span>
                      </p>
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>

        {/* COST TRANSPARENCY & ACTION BAR */}
        <div className="rounded-3xl card-spotlight p-6 sm:p-8 space-y-6">
          {/* Disclaimer */}
          <label className="flex items-start gap-3 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={disclaimerAccepted}
              onChange={(e) => setDisclaimerAccepted(e.target.checked)}
              className="mt-0.5 h-4 w-4 rounded border-line bg-background text-lime focus:ring-lime"
            />
            <span className="font-sans text-xs text-muted leading-relaxed">
              Tôi xác nhận có quyền sở hữu hoặc sử dụng video này và đồng ý với{" "}
              <a href="/terms" target="_blank" rel="noreferrer" className="text-lime hover:underline font-medium">
                Điều khoản dịch vụ &amp; Bản quyền
              </a>.
            </span>
          </label>

          {/* Cost Summary Box */}
          <div className="rounded-2xl bg-evergreen-dark/70 border border-lime/20 p-4 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
            <div className="space-y-0.5 font-mono text-xs">
              <div className="text-cream">
                Bạn sắp xử lý: <span className="font-bold text-lime">{videoCount}</span> video
              </div>
              <div className="text-muted text-[11px]">
                Phút ước tính (≥1 / video):{" "}
                <span className="text-lime font-bold">
                  {freeUsed > 0 ? `${freeUsed} Free ${creditsToUse > 0 ? `+ ${creditsToUse} phút` : ""}` : `${creditsToUse} phút`}
                </span>
                {" "}&middot; Số dư sau khi chạy (ước tính): <span className="text-cream font-bold">{balanceAfter} phút</span>
              </div>
            </div>

            <div className="font-mono text-[11px] text-muted">
              {totalAvailable < videoCount && (
                <span className="text-amber-400 font-semibold">
                  Cần nạp thêm ít nhất {videoCount - totalAvailable} phút
                </span>
              )}
            </div>
          </div>

          {/* Large CTA Button */}
          <button
            type="submit"
            disabled={submitting || videoCount === 0 || !disclaimerAccepted}
            className="w-full flex items-center justify-center gap-3 rounded-full bg-lime hover:bg-lime-hover text-background py-4 px-8 font-mono text-xs sm:text-sm font-bold uppercase tracking-wider glow-lime glow-lime-hover shadow-xl transition-all disabled:opacity-40 disabled:cursor-not-allowed disabled:shadow-none"
          >
            {submitting ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                <span>ĐANG XỬ LÝ TRONG HÀNG ĐỢI...</span>
              </>
            ) : videoCount === 0 ? (
              <span>Nhập video để bắt đầu</span>
            ) : videoCount > 1 ? (
              <>
                <Play className="h-4 w-4 fill-background" />
                <span>DỊCH {videoCount} VIDEO &middot; ~{Math.max(videoCount, creditsToUse)} PHÚT</span>
              </>
            ) : (
              <>
                <Play className="h-4 w-4 fill-background" />
                <span>BẮT ĐẦU DỊCH &amp; LỒNG TIẾNG ({creditsToUse > 0 ? `~${Math.max(1, creditsToUse)} PHÚT` : "DÙNG PHÚT FREE"})</span>
              </>
            )}
          </button>
        </div>
      </form>

      {/* 4. PROCESSING STATE (6-STEP PIPELINE) */}
      {jobLive && (
        <div className="rounded-3xl card-spotlight p-6 sm:p-8 space-y-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-line/60 pb-4">
            <div>
              <div className="font-mono text-[10px] text-muted uppercase tracking-wider">
                MÃ TIẾN TRÌNH // #{jobLive.job_id}
              </div>
              <h3 className="font-sans text-base font-bold text-cream mt-0.5 flex items-center gap-2">
                Trạng thái:
                <span
                  className={`font-mono text-xs uppercase px-2.5 py-0.5 rounded-full font-bold ${
                    jobLive.status === "done"
                      ? "bg-lime/20 text-lime border border-lime/40"
                      : jobLive.status === "error"
                      ? "bg-error-muted text-error-text border border-error-border"
                      : "bg-evergreen text-cream border border-line"
                  }`}
                >
                  {jobLive.status === "done" ? "Hoàn thành" : jobLive.status === "error" ? "Thất bại" : "Đang xử lý"}
                </span>
              </h3>
            </div>

            {/* Queue status */}
            {jobLive.queue_status && jobLive.status === "queued" && (
              <div className="flex items-center gap-2 rounded-full bg-lime/10 border border-lime/20 px-3.5 py-1 font-mono text-xs text-lime">
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                <span>Vị trí hàng đợi: {jobLive.queue_status.position} / {jobLive.queue_status.queue_len}</span>
              </div>
            )}
          </div>

          {/* 6-Step Pipeline Visualizer */}
          {jobLive.status !== "done" && (
            <div className="space-y-4">
              {/* Progress Bar */}
              <div className="w-full bg-background rounded-full h-2 overflow-hidden border border-line">
                <div
                  className="bg-lime h-full transition-all duration-500 rounded-full"
                  style={{ width: `${getPipelineSteps(jobLive).percent}%` }}
                />
              </div>

              {/* Steps List */}
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2">
                {getPipelineSteps(jobLive).steps.map((step, idx) => {
                  const currentIdx = getPipelineSteps(jobLive).currentIdx;
                  const isFinished = idx < currentIdx || jobLive.status === "done";
                  const isRunning = idx === currentIdx && jobLive.status === "running";

                  return (
                    <div
                      key={step.id}
                      className={`p-3 rounded-2xl border text-left font-mono text-xs transition-all ${
                        isFinished
                          ? "bg-evergreen/70 border-lime/40 text-cream"
                          : isRunning
                          ? "bg-evergreen border-lime text-lime font-bold shadow-[0_0_12px_rgba(197,242,110,0.2)]"
                          : "bg-background/40 border-line text-muted-dark"
                      }`}
                    >
                      <div className="flex items-center justify-between mb-1 text-[10px]">
                        <span>BƯỚC {idx + 1}</span>
                        {isFinished && <Check className="h-3 w-3 text-lime" />}
                        {isRunning && <Loader2 className="h-3 w-3 animate-spin text-lime" />}
                      </div>
                      <div className="text-[11px] font-sans font-semibold truncate" title={step.label}>
                        {step.label.split(" · ")[1]}
                      </div>
                    </div>
                  );
                })}
              </div>

              {jobLive.step && (
                <div className="p-3.5 rounded-2xl bg-background border border-line flex items-center gap-2.5 font-mono text-xs text-muted">
                  <Loader2 className="h-4 w-4 text-lime animate-spin shrink-0" />
                  <span>Bước hiện tại: <strong className="text-cream">{jobLive.step}</strong></span>
                </div>
              )}
            </div>
          )}

          {/* Error State */}
          {jobLive.status === "error" && (
            <div className="rounded-2xl bg-error-muted border border-error-border p-5 space-y-3">
              <div className="flex items-center gap-2 text-error-text font-sans font-bold text-sm">
                <AlertCircle className="h-5 w-5 shrink-0" />
                <span>Xử lý thất bại &middot; Credit không bị trừ hoặc đã được hoàn lại</span>
              </div>
              <p className="font-mono text-xs text-error-text leading-relaxed">
                {jobLive.error || "Có lỗi xảy ra trong quá trình tải hoặc xử lý video."}
              </p>
              <button
                type="button"
                onClick={() => {
                  setJobLive(null);
                  setActiveJobId(null);
                }}
                className="inline-flex items-center gap-2 rounded-full bg-evergreen hover:bg-evergreen-light border border-line px-5 py-2 font-mono text-xs font-bold text-cream transition-colors"
              >
                <RotateCcw className="h-3.5 w-3.5 text-lime" />
                <span>Thử lại</span>
              </button>
            </div>
          )}

          {/* Done State */}
          {jobLive.status === "done" && (
            <div className="space-y-6 pt-2">
              <div className="flex items-center gap-2 text-lime font-mono text-xs uppercase font-bold tracking-wider">
                <CheckCircle2 className="h-4 w-4" />
                <span>Video đã hoàn tất xử lý thành công</span>
              </div>

              <div className="rounded-2xl overflow-hidden bg-background border border-line aspect-[9/16] max-w-sm mx-auto shadow-2xl">
                <video
                  controls
                  className="w-full h-full object-contain"
                  src={`/api/jobs/${jobLive.job_id}/stream`}
                />
              </div>

              <div className="flex flex-wrap items-center justify-center gap-3">
                <a
                  href={`/api/jobs/${jobLive.job_id}/download`}
                  className="inline-flex items-center gap-2 rounded-full bg-lime hover:bg-lime-hover px-7 py-3.5 font-mono text-xs font-bold uppercase tracking-wider text-background glow-lime glow-lime-hover shadow-xl transition-all"
                >
                  <Download className="h-4 w-4" />
                  <span>TẢI VIDEO MP4</span>
                </a>

                {jobLive.artifacts?.cover_png && (
                  <a
                    href={`/api/jobs/${jobLive.job_id}/cover`}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-2 rounded-full glow-dark-btn px-6 py-3.5 font-mono text-xs font-semibold uppercase tracking-wider text-cream transition-all"
                  >
                    <span>TẢI ẢNH BÌA</span>
                  </a>
                )}
              </div>

              <p className="text-center font-mono text-[10px] uppercase tracking-wider text-muted-dark">
                FILE ĐƯỢC LƯU TRỮ 24 GIỜ VÀ TỰ ĐỘNG XÓA ĐỂ BẢO VỆ QUYỀN RIÊNG TƯ
              </p>
            </div>
          )}
        </div>
      )}

      {/* Multiple Videos Queue List */}
      {batchJobs.length > 1 && (
        <div className="rounded-3xl card-spotlight p-6 space-y-4">
          <div className="flex items-center justify-between border-b border-line/60 pb-3">
            <h3 className="font-mono text-xs uppercase tracking-widest text-cream font-bold flex items-center gap-2">
              <ListOrdered className="h-4 w-4 text-lime" />
              DANH SÁCH {batchJobs.length} VIDEO ĐÃ ĐƯỢC XẾP HÀNG
            </h3>
            <span className="font-mono text-[10px] text-muted uppercase">
              Hệ thống xử lý tuần tự từng clip
            </span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-3">
            {batchJobs.map((bJob, idx) => (
              <button
                key={bJob.job_id || idx}
                type="button"
                onClick={() => setActiveJobId(bJob.job_id)}
                className={`p-3 rounded-2xl border text-left transition-all font-mono text-xs ${
                  activeJobId === bJob.job_id
                    ? "bg-evergreen border-lime text-cream shadow-md"
                    : "bg-background/80 border-line text-muted hover:text-cream hover:border-line/80"
                }`}
              >
                <div className="flex items-center justify-between text-[10px] mb-1">
                  <span className="text-lime font-bold">#{idx + 1}</span>
                  <span className="uppercase">{bJob.job_id}</span>
                </div>
                <div className="truncate font-sans font-semibold text-cream text-xs">
                  {bJob.title || `Video ${idx + 1}`}
                </div>
                {activeJobId === bJob.job_id && (
                  <div className="text-[10px] text-lime mt-1 flex items-center gap-1 font-bold">
                    <span className="h-1.5 w-1.5 rounded-full bg-lime animate-pulse" />
                    Đang xem video này
                  </div>
                )}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* MOBILE STICKY BOTTOM ACTION BAR */}
      <div className="sm:hidden fixed bottom-0 left-0 right-0 z-40 bg-background/95 backdrop-blur-xl border-t border-line p-3.5 flex items-center justify-between gap-3 shadow-[0_-10px_30px_rgba(0,0,0,0.5)]">
        <div className="font-mono text-xs">
          <div className="text-[9px] uppercase text-muted">SỐ DƯ</div>
          <div className="font-bold text-lime">{currentCredits} CR</div>
        </div>
        <button
          type="button"
          onClick={handleStartJob}
          disabled={submitting || videoCount === 0 || !disclaimerAccepted}
          className="flex-1 py-3 px-4 rounded-full bg-lime text-background font-mono text-xs font-bold uppercase tracking-wider glow-lime disabled:opacity-40"
        >
          {submitting ? "Đang xử lý..." : videoCount === 0 ? "Nhập video" : `Bắt đầu (${videoCount} video)`}
        </button>
      </div>
    </div>
  );
}

export default function DichLePage() {
  return (
    <React.Suspense
      fallback={
        <div className="mx-auto max-w-xl px-4 py-28 text-center space-y-4">
          <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-evergreen border border-line text-lime mx-auto animate-pulse">
            <Loader2 className="h-5 w-5 animate-spin" />
          </div>
          <p className="font-mono text-xs text-muted">Đang tải công cụ dịch...</p>
        </div>
      }
    >
      <DichLeContent />
    </React.Suspense>
  );
}
