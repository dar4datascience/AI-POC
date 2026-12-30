import type { ArenaPreset } from "../types/api";

interface Props {
  presets: ArenaPreset[];
  onSelect: (preset: ArenaPreset) => void;
  disabled?: boolean;
}

/** Clickable curated-topic chips shared by the lab pages. */
export function PresetChips({ presets, onSelect, disabled }: Props) {
  if (presets.length === 0) return null;
  return (
    <div className="flex flex-wrap gap-1.5">
      {presets.map((p) => (
        <button
          key={p.id}
          type="button"
          disabled={disabled}
          onClick={() => onSelect(p)}
          title={p.topic}
          className="rounded-full border border-slate-700 bg-slate-900 px-2.5 py-1 text-[11px] text-slate-400 transition hover:border-indigo-500/60 hover:text-indigo-300 disabled:opacity-40"
        >
          {p.title}
        </button>
      ))}
    </div>
  );
}
