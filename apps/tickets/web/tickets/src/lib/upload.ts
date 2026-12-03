// Uploading one image: the browser PUTs the bytes to the signed URL start_upload
// returned, with progress (spec §17 goal 5).

/** A signed URL as a path on this page's own origin. The server signs absolute URLs
 *  (`files_route.base_url`), but the file route is the API this page came from, and
 *  the signature covers the path and query only. Keeping the path makes it work from
 *  any address the page was opened at. */
export function sameOrigin(url: string | null | undefined): string | undefined {
  if (!url) return undefined;
  const u = new URL(url, window.location.origin);
  return `${u.pathname}${u.search}`;
}

export const ACCEPTED = ["image/jpeg", "image/png", "image/webp"];

/** PUT `file` to `url`, reporting progress from 0 to 1. Rejects with the server's
 *  answer when it isn't a 2xx. */
export function putFile(
  url: string,
  file: Blob,
  headers: Record<string, string>,
  onProgress: (fraction: number) => void,
): { done: Promise<void>; abort: () => void } {
  const xhr = new XMLHttpRequest();
  const done = new Promise<void>((resolve, reject) => {
    xhr.open("PUT", sameOrigin(url) ?? url);
    for (const [k, v] of Object.entries(headers)) xhr.setRequestHeader(k, v);
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress(e.loaded / e.total);
    };
    xhr.onload = () =>
      xhr.status >= 200 && xhr.status < 300
        ? resolve()
        : reject(new Error(`upload refused (${xhr.status}) ${xhr.responseText}`.trim()));
    xhr.onerror = () => reject(new Error("upload failed: network error"));
    xhr.onabort = () => reject(new Error("upload cancelled"));
    xhr.send(file);
  });
  return { done, abort: () => xhr.abort() };
}
