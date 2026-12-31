import { useState } from "react";
import { KeyRound, CloudUpload, CloudDownload, Trash2 } from "lucide-react";
import { readReports, report, type RecordOfRun } from "./history";

const hex = (bytes: Uint8Array) =>
  Array.from(bytes, (x) => x.toString(16).padStart(2, "0")).join("");
const bytes = (s: string) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
const b64 = (x: Uint8Array) => btoa(String.fromCharCode(...x));
const utf8 = new TextEncoder();
async function vault(secret: string, method: string, rows: RecordOfRun[]) {
  const derive = (purpose: string) =>
    crypto.subtle.digest(
      "SHA-256",
      utf8.encode("verdikt.v1." + purpose + "." + secret),
    );
  const auth = hex(new Uint8Array(await derive("auth")));
  const aes = await crypto.subtle.importKey(
    "raw",
    await derive("data"),
    "AES-GCM",
    false,
    ["encrypt", "decrypt"],
  );
  let body: string | undefined;
  if (method === "PUT") {
    const raw = utf8.encode(JSON.stringify(rows.map(report)));
    if (raw.byteLength > 49152 - 16)
      throw Error("Snapshot exceeds 48 KiB. Select a smaller report.");
    const iv = crypto.getRandomValues(new Uint8Array(12));
    const encrypted = await crypto.subtle.encrypt(
      { name: "AES-GCM", iv },
      aes,
      raw,
    );
    body = JSON.stringify({
      iv: b64(iv),
      data: b64(new Uint8Array(encrypted)),
    });
  }
  const response = await fetch("/api/vault", {
    method,
    headers: {
      Authorization: "Bearer " + auth,
      "Content-Type": "application/json",
    },
    body,
    cache: "no-store",
    credentials: "omit",
    redirect: "error",
    signal: AbortSignal.timeout(15000),
  });
  if (!response.ok)
    throw Error(
      response.status === 404
        ? "No backup for this key. Verify the key or check the expiry."
        : response.status === 429
          ? "Too many attempts. Wait a minute."
          : "Backup service unavailable. Your local history is unchanged.",
    );
  if (method === "GET") {
    try {
      const { iv, data } = await response.json();
      const raw = await crypto.subtle.decrypt(
        { name: "AES-GCM", iv: bytes(iv) },
        aes,
        bytes(data),
      );
      return readReports(new TextDecoder().decode(raw));
    } catch {
      throw Error("Could not verify the encrypted backup. Nothing imported.");
    }
  }
  if (!(await response.json()).ok) throw Error("Could not confirm the change.");
}

export function Vault({
  rows,
  restore,
}: {
  rows: RecordOfRun[];
  restore: (r: RecordOfRun[]) => void;
}) {
  const [key, change] = useState("");
  const [notice, set] = useState("");
  const [busy, wait] = useState(false);
  const [show, reveal] = useState(false);
  const [single, choose] = useState(false);
  async function submit(method: string) {
    if (!/^[a-f0-9]{64}$/.test(key))
      return set("Enter the 64-character key or generate one.");
    if (
      method !== "GET" &&
      !confirm(
        method === "PUT"
          ? "Replace any backup for this key? Keep your key somewhere safe before leaving."
          : "Permanently remove this encrypted backup?",
      )
    )
      return;
    wait(true);
    set("Contacting the vault…");
    try {
      const found = await vault(key, method, single ? rows.slice(0, 1) : rows);
      if (found) restore(found);
      set(
        found
          ? "Restored " + found.length + " reports into this tab."
          : method === "PUT"
            ? "Encrypted backup saved. Copy your key now."
            : "Backup removed.",
      );
    } catch (e) {
      set(e instanceof Error ? e.message : "Backup failed.");
    } finally {
      wait(false);
    }
  }
  return (
    <div className="vd-stack">
      <p>
        Move reports between devices with a private key. Names, file paths,
        locations and findings are encrypted in the browser. Arguments and
        outputs are excluded.
      </p>
      <p>
        One snapshot per key, up to 48 KiB. Saving replaces it and restarts a
        14-day expiry. Anyone with your key can read or remove the backup. Keep
        it safe. We cannot recover it.
      </p>
      <button
        className="secondary"
        disabled={busy}
        onClick={() => {
          if (
            key &&
            !confirm("Generate another key? Save your current key first.")
          )
            return;
          change(hex(crypto.getRandomValues(new Uint8Array(32))));
          set("Copy the new key to your password manager.");
        }}
      >
        <KeyRound /> Generate key
      </button>
      <label>
        Workspace key
        <input
          autoComplete="off"
          spellCheck={false}
          maxLength={64}
          type={show ? "text" : "password"}
          value={key}
          disabled={busy}
          onChange={(e) => {
            change(e.target.value.trim());
            set("");
          }}
        />
      </label>
      <div className="vd-actions">
        <button onClick={() => reveal(!show)}>
          {show ? "Hide key" : "Show key"}
        </button>
        <button
          disabled={!key}
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(key);
              set("Key copied. Save it privately.");
            } catch {
              set("Show the key and copy it manually.");
            }
          }}
        >
          Copy key
        </button>
      </div>
      <label className="vd-check">
        <input
          type="checkbox"
          checked={single}
          onChange={(e) => choose(e.target.checked)}
        />
        Back up only the newest report
      </label>
      <div className="vd-actions">
        <button
          className="primary"
          disabled={!rows.length || busy}
          onClick={() => submit("PUT")}
        >
          <CloudUpload /> Save backup
        </button>
        <button disabled={busy} onClick={() => submit("GET")}>
          <CloudDownload /> Restore
        </button>
        <button disabled={busy} onClick={() => submit("DELETE")}>
          <Trash2 /> Delete backup
        </button>
      </div>
      <p role="status">{notice}</p>
    </div>
  );
}
