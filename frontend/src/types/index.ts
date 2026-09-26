export interface Account {
  account_id: string;
  token: string;
  email?: string;
  free_remaining: number;
  credits: number;
  total_available: number;
  minutes_remaining?: number;
  credit_unit?: "minute" | string;
  gemini_api_key?: string;
  can_process: boolean;
  packages: CreditPackage[];
}

export interface CreditPackage {
  id: string;
  name: string;
  amount?: number;
  price_vnd?: number;
  credits: number;
  desc?: string;
  description?: string;
}

export interface JobLiveFields {
  job_id: string;
  status: "idle" | "queued" | "running" | "done" | "error";
  step?: string;
  error?: string;
  output?: string;
  source_duration?: number;
  cover_top?: number;
  cover_bottom?: number;
  queue_status?: {
    queue_len: number;
    position: number;
    is_active: boolean;
  };
  artifacts?: {
    output?: string;
    cover_png?: string;
    reels_parts?: string[];
  };
}

export interface ChannelItem {
  id: string;
  name: string;
  url?: string;
  urls?: string[];
  label?: string;
  handle?: string;
  max_videos_per_day?: number;
  voice?: string;
  voice_style?: string;
  subtitle_preset?: string;
  cover_top?: number;
  cover_bottom?: number;
  speed?: string;
  preset?: string;
  watermark?: string;
  watermark_handle?: string;
  watermark_pos?: string;
  avatar?: string;
  avatar_url?: string;
  gemini_api_key?: string;
  video_count?: number;
  exported_count?: number;
  running_count?: number;
  created_at?: string;
}

export interface LibraryItem {
  job_id: string;
  status: string;
  stage?: string;
  progress?: number;
  filename?: string;
  title?: string;
  url?: string;
  output_url?: string;
  created_at?: string;
  channel_id?: string;
  channel_name?: string;
  output?: string;
  output_ready?: boolean;
  cover_ready?: boolean;
  cover_url?: string;
  cover_title?: string;
  parts?: Array<{ index: number; name: string; url: string }>;
  reels_parts?: string[];
  douyin_id?: string;
}

