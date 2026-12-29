import { useEffect, useRef, useState } from "react";
import { CornerDownLeft, Terminal, X } from "lucide-react";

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
  const keys = navigator.platform.includes("Mac") ? "⌘K" : "Ctrl K";
  const modal = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const [query, change] = useState("");
  const [index, move] = useState(0);
  function open() {
    change("");
    move(0);
    modal.current?.showModal();
    input.current?.focus();
  }
  useEffect(() => {
    const shortcut = (e: KeyboardEvent) => {
      if (
        (e.ctrlKey || e.metaKey) &&
        e.key.toLowerCase() === "k" &&
        !document.querySelector("dialog[open]")
      ) {
        e.preventDefault();
        open();
      }
    };
    document.addEventListener("keydown", shortcut);
    return () => document.removeEventListener("keydown", shortcut);
  }, []);
  const terms = query.toLowerCase().split(/\s+/);
  const list = actions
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
