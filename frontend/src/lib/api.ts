import { Account, ChannelItem, JobLiveFields, LibraryItem } from "@/types";

export const getApiBase = () => {
  if (process.env.NEXT_PUBLIC_API_URL) {
    return process.env.NEXT_PUBLIC_API_URL.replace(/\/$/, "");
  }
  if (typeof window === "undefined") return "http://127.0.0.1:8765";
  if (window.location.port === "3000") return "http://127.0.0.1:8765";
  if (
    typeof window !== "undefined" &&
    (window.location.hostname.includes("vercel.app") ||
      window.location.hostname.includes("douyintrans.com"))
  ) {
    return "https://douyintrans-backend.onrender.com";
  }
  return "";
};

export const getDownloadUrl = () => {
  const base = getApiBase();
  return base ? `${base}/api/app/download` : "/api/app/download";
};

export async function fetchApi<T>(
  endpoint: string,
  options: RequestInit = {},
  token?: string
): Promise<T> {
  const base = getApiBase();
  const url = `${base}${endpoint}`;
  const headers = new Headers(options.headers || {});

  if (token) {
    headers.set("x-account-token", token);
  }

  const res = await fetch(url, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let errorDetail = `Lỗi ${res.status}: ${res.statusText}`;
    try {
      const errJson = await res.json();
      if (errJson.detail) errorDetail = errJson.detail;
    } catch {
      // ignore
    }
    throw new Error(errorDetail);
  }

  return res.json() as Promise<T>;
}

export const api = {
  // Account & Auth
  getMe: (token?: string) =>
    fetchApi<Account>("/api/account/me", { method: "GET" }, token),

  login: (email: string, password: string) =>
    fetchApi<{ success: boolean; token: string; email: string; free_remaining: number; credits: number }>(
      "/api/auth/login",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      }
    ),

  register: (email: string, password: string) =>
    fetchApi<{ success: boolean; token: string; email: string; free_remaining: number; credits: number }>(
      "/api/auth/register",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      }
    ),

  logout: () =>
    fetchApi<{ success: boolean; message: string }>("/api/auth/logout", {
      method: "POST",
    }),

  loginWithGoogle: (accessToken: string) =>
    fetchApi<{ success: boolean; token: string; email: string; free_remaining: number; credits: number }>(
      "/api/auth/google",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ access_token: accessToken }),
      }
    ),

  // Payment
  createPaymentOrder: (packageId: string, token: string) => {
    const formData = new FormData();
    formData.append("package_id", packageId);
    formData.append("account_token", token);
    return fetchApi<{
      success: boolean;
      order_id: string;
      checkout_url: string;
      qr_code: string;
      amount: number;
    }>("/api/payment/create-order", { method: "POST", body: formData }, token);
  },

  checkPaymentStatus: (orderId: string, token: string) =>
    fetchApi<{
      status: string;
      credits: number;
      free_remaining: number;
      paid_at?: string;
    }>(`/api/payment/check/${orderId}`, { method: "GET" }, token),

  // Single Job Processing
  startJob: (formData: FormData, token: string) =>
    fetchApi<{ success: boolean; job_id: string }>(
      "/api/jobs/start",
      { method: "POST", body: formData },
      token
    ),

  getJobLive: (jobId: string) =>
    fetchApi<JobLiveFields>(`/api/jobs/${jobId}/live`),

  getQueueStatus: (jobId: string) =>
    fetchApi<{
      job_id: string;
      queue_len: number;
      position: number;
      is_active: boolean;
    }>(`/api/jobs/${jobId}/queue-status`),

  // Channels
  getChannels: () =>
    fetchApi<{ channels: ChannelItem[]; max_channels: number }>(
      "/api/channels"
    ),

  saveChannel: (channel: Partial<ChannelItem>) =>
    fetchApi<{ success: boolean; channel: ChannelItem }>("/api/channels", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(channel),
    }),

  deleteChannel: (channelId: string) =>
    fetchApi<{ success: boolean }>(`/api/channels/${channelId}`, {
      method: "DELETE",
    }),

  uploadChannelAvatar: (channelId: string, file: File) => {
    const formData = new FormData();
    formData.append("avatar", file);
    return fetchApi<{ ok: boolean; avatar: string; avatar_url: string }>(
      `/api/channels/${channelId}/avatar`,
      { method: "POST", body: formData }
    );
  },

  // Library
  getLibrary: async (channelId?: string) => {
    const query = channelId ? `?channel_id=${channelId}` : "";
    const res = await fetchApi<{ items: LibraryItem[] } | LibraryItem[]>(`/api/library${query}`);
    if (Array.isArray(res)) return res;
    return res?.items || [];
  },

  moveLibraryItem: (jobId: string, channelId: string, channelName?: string) =>
    fetchApi<{ ok: boolean; job_id: string; channel_id: string; channel_name: string }>(
      `/api/library/${jobId}/move`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ channel_id: channelId, channel_name: channelName || "" }),
      }
    ),

  deleteLibraryItem: (jobId: string) =>
    fetchApi<{ ok: boolean; deleted: string }>(`/api/library/${jobId}`, {
      method: "DELETE",
    }),

  // App Package Info
  getPackageInfo: () =>
    fetchApi<{ available: boolean; filename: string; size_mb: number; url: string }>(
      "/api/app/package-info"
    ),

  // Gemini Key Management (BYOK)
  validateGeminiKey: (apiKey: string, model: string = "gemini-2.5-flash") =>
    fetchApi<{ valid: boolean; message: string }>("/api/gemini/validate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ api_key: apiKey, model }),
    }),

  saveAccountGeminiKey: (apiKey: string, token?: string) =>
    fetchApi<{ ok: boolean; message: string }>("/api/account/gemini-key", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ gemini_api_key: apiKey }),
    }, token),
};
