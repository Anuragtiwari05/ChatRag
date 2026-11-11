// youtube.ts
// Small helpers for YouTube links. The same rules run on the server
// (parse_video_id in app/youtube.py), so a link that passes here is accepted there.

const VIDEO_ID = /^[A-Za-z0-9_-]{11}$/;

/** Returns the 11 character video id from a watch, youtu.be, Shorts or embed link, or null. */
export function parseYouTubeId(input: string): string | null {
  let text = input.trim();
  if (!text) return null;
  if (!text.includes('://')) text = `https://${text}`;

  let url: URL;
  try {
    url = new URL(text);
  } catch {
    return null;
  }

  const host = url.hostname.toLowerCase().replace(/^www\./, '').replace(/^m\./, '');
  const parts = url.pathname.split('/').filter(Boolean);

  let candidate: string | null = null;
  if (host === 'youtu.be') {
    candidate = parts[0] ?? null;
  } else if (['youtube.com', 'music.youtube.com', 'youtube-nocookie.com'].includes(host)) {
    if (url.pathname.replace(/\/$/, '') === '/watch') {
      candidate = url.searchParams.get('v');
    } else if (parts.length >= 2 && ['shorts', 'embed', 'live'].includes(parts[0])) {
      candidate = parts[1];
    }
  }
  return candidate && VIDEO_ID.test(candidate) ? candidate : null;
}

export function thumbnailUrl(videoId: string): string {
  return `https://img.youtube.com/vi/${videoId}/hqdefault.jpg`;
}

/** "03:20" -> 200, "1:02:03" -> 3723. Returns null if it is not a time. */
export function timeToSeconds(time: string): number | null {
  const match = /^(\d{1,2}):(\d{2})(?::(\d{2}))?$/.exec(time.trim());
  if (!match) return null;
  const [, a, b, c] = match;
  return c === undefined ? Number(a) * 60 + Number(b) : Number(a) * 3600 + Number(b) * 60 + Number(c);
}

/** Link that opens the video at a moment: https://www.youtube.com/watch?v=ID&t=200s */
export function videoLinkAt(videoUrl: string, time: string): string {
  const seconds = timeToSeconds(time);
  if (seconds === null) return videoUrl;
  return `${videoUrl}${videoUrl.includes('?') ? '&' : '?'}t=${seconds}s`;
}

/** Checks an article address and returns it with https:// added if it was missing. */
export function normalizeWebUrl(input: string): string | null {
  let text = input.trim();
  if (!text || /\s/.test(text)) return null;
  if (!text.includes('://')) text = `https://${text}`;
  try {
    const url = new URL(text);
    if (!['http:', 'https:'].includes(url.protocol)) return null;
    if (!url.hostname.includes('.')) return null;
    return url.toString();
  } catch {
    return null;
  }
}
