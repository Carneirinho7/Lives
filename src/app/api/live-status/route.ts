import { NextResponse } from "next/server";
import { getAuthenticatedProfile, ProfileAccessError } from "@/backend/profile";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

type Platform = "twitch" | "kick";
type Channel = { id: string; channelName: string; platform: Platform };
type LiveStatus = "live" | "offline" | "unknown";
const tokenCache = new Map<string, { value: string; expiresAt: number }>();

const uniqueBatches = <T,>(items: T[], size: number) => {
  const batches: T[][] = [];
  for (let index = 0; index < items.length; index += size) batches.push(items.slice(index, index + size));
  return batches;
};

async function appToken(url: string, clientId: string, clientSecret: string) {
  const cacheKey = `${url}:${clientId}`;
  const cached = tokenCache.get(cacheKey);
  if (cached && cached.expiresAt > Date.now() + 60_000) return cached.value;
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ client_id: clientId, client_secret: clientSecret, grant_type: "client_credentials" }),
    cache: "no-store",
  });
  if (!response.ok) throw new Error(`Token request failed (${response.status})`);
  const payload = await response.json() as { access_token?: unknown; expires_in?: unknown };
  if (typeof payload.access_token !== "string") throw new Error("Token response was invalid");
  const expiresIn = typeof payload.expires_in === "number" ? payload.expires_in : 3600;
  tokenCache.set(cacheKey, { value: payload.access_token, expiresAt: Date.now() + expiresIn * 1000 });
  return payload.access_token;
}

async function twitchStatuses(channels: Channel[]): Promise<Record<string, LiveStatus>> {
  const clientId = process.env.TWITCH_CLIENT_ID;
  const clientSecret = process.env.TWITCH_CLIENT_SECRET;
  if (!clientId || !clientSecret || channels.length === 0) return {};

  const token = await appToken("https://id.twitch.tv/oauth2/token", clientId, clientSecret);
  const statuses: Record<string, LiveStatus> = {};
  for (const batch of uniqueBatches(channels, 100)) {
    const url = new URL("https://api.twitch.tv/helix/streams");
    url.searchParams.set("first", "100");
    for (const channel of batch) url.searchParams.append("user_login", channel.channelName);
    const response = await fetch(url, { headers: { "Client-Id": clientId, Authorization: `Bearer ${token}` }, cache: "no-store" });
    if (!response.ok) throw new Error(`Twitch request failed (${response.status})`);
    const payload = await response.json() as { data?: Array<{ user_login?: string }> };
    const liveLogins = new Set((payload.data ?? []).map((stream) => stream.user_login?.toLowerCase()).filter((login): login is string => Boolean(login)));
    for (const channel of batch) statuses[channel.id] = liveLogins.has(channel.channelName.toLowerCase()) ? "live" : "offline";
  }
  return statuses;
}

async function kickStatuses(channels: Channel[]): Promise<Record<string, LiveStatus>> {
  const clientId = process.env.KICK_CLIENT_ID;
  const clientSecret = process.env.KICK_CLIENT_SECRET;
  if (!clientId || !clientSecret || channels.length === 0) return {};

  const token = await appToken("https://id.kick.com/oauth/token", clientId, clientSecret);
  const statuses: Record<string, LiveStatus> = {};
  for (const batch of uniqueBatches(channels, 100)) {
    const url = new URL("https://api.kick.com/public/v1/channels");
    for (const channel of batch) url.searchParams.append("slug", channel.channelName);
    const response = await fetch(url, { headers: { Authorization: `Bearer ${token}`, Accept: "application/json" }, cache: "no-store" });
    if (!response.ok) throw new Error(`Kick request failed (${response.status})`);
    const payload = await response.json() as { data?: Array<{ slug?: string; stream?: { is_live?: boolean } | null }> };
    const liveBySlug = new Map((payload.data ?? []).map((entry) => [entry.slug?.toLowerCase(), entry.stream?.is_live === true]));
    for (const channel of batch) {
      const live = liveBySlug.get(channel.channelName.toLowerCase());
      statuses[channel.id] = live === undefined ? "offline" : live ? "live" : "offline";
    }
  }
  return statuses;
}

export async function POST(request: Request) {
  try {
    const authenticated = await getAuthenticatedProfile({ skipLegacyImport: true });
    if (!authenticated) return NextResponse.json({ error: "Entre na sua conta para continuar." }, { status: 401 });

    const input: unknown = await request.json();
    if (!input || typeof input !== "object" || !("channels" in input) || !Array.isArray(input.channels)) {
      return NextResponse.json({ error: "Lista de canais inválida." }, { status: 400 });
    }
    const channels = (input.channels as unknown[]).filter((item): item is Channel => {
      if (!item || typeof item !== "object") return false;
      const value = item as Partial<Channel>;
      return typeof value.channelName === "string" && /^[a-z0-9_]{1,100}$/i.test(value.channelName) && (value.platform === "twitch" || value.platform === "kick") && value.id === `${value.platform}-${value.channelName.toLowerCase()}`;
    }).slice(0, 500);

    const results = await Promise.allSettled([
      twitchStatuses(channels.filter((channel) => channel.platform === "twitch")),
      kickStatuses(channels.filter((channel) => channel.platform === "kick")),
    ]);
    const statuses: Record<string, LiveStatus> = {};
    results.forEach((result, index) => {
      if (result.status === "fulfilled") Object.assign(statuses, result.value);
      else console.error(`[api/live-status] ${index === 0 ? "Twitch" : "Kick"} lookup failed`, result.reason);
    });
    return NextResponse.json({ statuses }, { headers: { "Cache-Control": "no-store" } });
  } catch (error) {
    if (error instanceof ProfileAccessError) return NextResponse.json({ error: error.message }, { status: error.status });
    console.error("[api/live-status] Failed to check channels", error);
    return NextResponse.json({ error: "Não foi possível consultar o status das lives agora." }, { status: 503 });
  }
}
