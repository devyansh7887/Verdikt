import { setSingleKeys, useSingleKeys } from "./shortcuts";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Check, CornerDownLeft, Keyboard, Terminal, X } from "lucide-react";
import "./preferences.css";

const themes = ["Mint", "Amber", "Ice"] as const;
type Theme = (typeof themes)[number];
const themeKey = "verdikt.theme";

function savedTheme(): Theme {
  try {
    const saved = localStorage.getItem(themeKey);
    return themes.find((name) => name === saved) ?? "Mint";
  } catch {
    return "Mint";
  }
}

function KeyGuide({ rows }: { rows: string[][] }) {
  return (
    <ul className="key-guide">
      {rows.map(([action, ...keys]) => (
        <li key={action}>
          {action}
          <span>
            {keys.map((key) => (
              <kbd key={key}>{key}</kbd>
            ))}
          </span>
        </li>
      ))}
    </ul>
  );
}

type Action = { name: string; run: () => void };
export const go = (name: string, hash: string): Action => ({
  name,
  run: () => {
    location.hash = hash;
  },
});

export const destinations = [
  go("runs  Browse traces", "#runs"),
  go("reports  Compare versions", "#reports"),
  go("review  Blind review", "#review"),
];

// Explicit action list only. Terminal commands never evaluate user text.
export function Commands({ actions }: { actions: Action[] }) {
  const singleKeys = useSingleKeys();
  const keys = navigator.platform.includes("Mac") ? "⌘K" : "Ctrl K";
  const modal = useRef<HTMLDialogElement>(null);
  const settings = useRef<HTMLDialogElement>(null);
  const [theme, setTheme] = useState(savedTheme);
  const [temporary, setTemporary] = useState(false);
  useLayoutEffect(() => {
    const { dataset } = document.documentElement;
    dataset.theme = theme;
    return () => {
      delete dataset.theme;
    };
  }, [theme]);
  function applyTheme(next: Theme) {
    setTheme(next);
    try {
      localStorage.setItem(themeKey, next);
      setTemporary(false);
    } catch {
      setTemporary(true);
    }
  }
  const openSettings = () => settings.current?.showModal();
  const input = useRef<HTMLInputElement>(null);
  const [query, change] = useState("");
  const [index, move] = useState(0);
  function open() {
    change("");
    move(0);
    modal.current?.showModal();
    input.current?.focus();
  }
  useLayoutEffect(() => {
    const shortcut = (e: KeyboardEvent) => {
      if (
        e.defaultPrevented ||
        e.isComposing ||
        e.altKey ||
        e.repeat ||
        document.querySelector("dialog[open]") ||
        (e.target instanceof HTMLElement &&
          (e.target.isContentEditable ||
            e.target.closest("input, textarea, select, [role=textbox]")))
      )
        return;
      if (e.ctrlKey || e.metaKey) {
        if (e.key.toLowerCase() !== "k" || e.shiftKey) return;
        e.preventDefault();
        open();
      } else if (singleKeys && e.key === "?") {
        e.preventDefault();
        openSettings();
      }
    };
    document.addEventListener("keydown", shortcut);
    return () => document.removeEventListener("keydown", shortcut);
  }, [singleKeys]);
  const terms = query.toLowerCase().split(/\s+/);
  const list = [
    ...actions.slice(0, 1),
    { name: "shortcuts  Keyboard help & theme", run: openSettings },
    ...themes.map((name) => ({
      name: "theme  " + name,
      run: () => applyTheme(name),
    })),
    ...actions.slice(1),
  ]
    .filter((a) => terms.every((t) => a.name.toLowerCase().includes(t)))
    .slice(0, 40);
  const selected = Math.min(index, list.length - 1);
  useEffect(() => {
    if (modal.current?.open)
      modal.current
        .querySelector('[aria-selected="true"]')
        ?.scrollIntoView({ block: "nearest" });
  }, [selected, query]);
  function run(action: Action) {
    modal.current?.close();
    action.run();
  }
  return (
    <>
      <div className="command-bar">
        <button
          className="cmd"
          aria-label={"Commands " + keys}
          aria-keyshortcuts="Control+k Meta+k"
          title="Commands (Ctrl K or ⌘ K)"
          onClick={open}
        >
          <Terminal />
          <span>Commands</span>
          <kbd>{keys}</kbd>
        </button>
        <button
          className="shortcut-button"
          title={singleKeys ? "Shortcuts & theme (?)" : "Shortcuts & theme"}
          aria-label="Shortcuts & theme"
          aria-keyshortcuts={singleKeys ? "?" : undefined}
          aria-haspopup="dialog"
          onClick={openSettings}
        >
          <Keyboard aria-hidden="true" />
        </button>
      </div>
      <dialog
        ref={settings}
        className="key-settings"
        aria-labelledby="key-settings-title"
      >
        <div className="sectionTitle">
          <Keyboard aria-hidden="true" />
          <h2 id="key-settings-title">Shortcuts &amp; theme</h2>
          <button
            aria-label="Close shortcuts"
            onClick={() => settings.current?.close()}
          >
            <X />
          </button>
        </div>
        <div className="pad">
          <h3 id="theme-label">Terminal theme</h3>
          <div
            className="theme-options"
            role="group"
            aria-labelledby="theme-label"
          >
            {themes.map((name) => (
              <button
                key={name}
                data-swatch={name}
                aria-pressed={theme === name}
                onClick={() => applyTheme(name)}
              >
                {name}
                {theme === name && <Check aria-hidden="true" />}
              </button>
            ))}
          </div>
          <label className="single-keys">
            <input
              type="checkbox"
              checked={singleKeys}
              onChange={(e) => setTemporary(!setSingleKeys(e.target.checked))}
            />
            Enable single-key shortcuts (F, C, ?)
          </label>
          {temporary && (
            <small role="status">
              Storage unavailable. This preference lasts for this view.
            </small>
          )}
          <h3>Workspace</h3>
          <KeyGuide
            rows={[
              ["Open commands", keys],
              ["Select command", "↑", "↓"],
              ["Run command", "Enter"],
              ["Shortcuts & theme", "?"],
              ["Close dialog", "Esc"],
            ]}
          />
          <h3>When inspecting a trace</h3>
          <KeyGuide
            rows={[
              ["Jump to suspected failure", "F"],
              ["Compare traces", "C"],
              ["Move along timeline", "↑", "↓"],
              ["First or last step", "Home", "End"],
              ["Inspect focused step", "Enter"],
            ]}
          />
          <p>
            Focus a timeline step to navigate with arrow keys. Jump requires a
            candidate.
          </p>
        </div>
      </dialog>
      <dialog ref={modal} aria-label="Commands" className="palette">
        <div className="prompt">
          <Terminal />
          <input
            ref={input}
            role="combobox"
            autoComplete="off"
            aria-label="Find command"
            aria-expanded="true"
            aria-controls="cmd-results"
            aria-activedescendant={
              selected >= 0 ? "cmd-" + selected : undefined
            }
            value={query}
            placeholder="Find a command…"
            onChange={(e) => {
              change(e.target.value);
              move(0);
            }}
            onKeyDown={(e) => {
              if (!list.length || e.nativeEvent.isComposing) return;
              if (e.key === "Enter") {
                e.preventDefault();
                run(list[selected]);
              }
              if (["ArrowDown", "ArrowUp"].includes(e.key)) {
                e.preventDefault();
                move(
                  (selected + (e.key === "ArrowDown" ? 1 : -1) + list.length) %
                    list.length,
                );
              }
            }}
          />
          <button
            aria-label="Close commands"
            onClick={() => modal.current?.close()}
          >
            <X />
          </button>
        </div>
        <div role="listbox" aria-label="Matching commands" id="cmd-results">
          {list.map((a, i) => (
            <div
              id={"cmd-" + i}
              key={i}
              role="option"
              aria-selected={selected === i}
              onClick={() => run(a)}
            >
              <span>{a.name}</span>
              {i === selected && <CornerDownLeft />}
            </div>
          ))}
        </div>
        {!list.length && <p role="status">No matching commands.</p>}
        <footer>
          ↑ ↓ select <span>Enter run</span> Esc close
        </footer>
      </dialog>
    </>
  );
}
