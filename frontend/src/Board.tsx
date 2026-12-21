import { useRef } from "react";
import type { Group } from "./api";

const CLUES: Record<string, string> = { phone: "same number", email: "same address", site: "same website", chat: "same chat name" };

/** A corkboard: each report is a slip of paper, tied with red string to a note saying what links them. */
export default function Board({ groups, picked, pick }: { groups: Group[] | null; picked: string | null; pick: (id: string | null) => void }) {
  const seen = useRef<Set<string> | null>(null);
  if (!groups) return null;
  const first = !seen.current;
  seen.current ??= new Set();
  const shown = [...groups].sort((a, b) => b.reports.length - a.reports.length).slice(0, innerWidth < 640 ? 6 : 12);
  return (
    <div className="cork grid w-full max-w-[880px] grid-cols-[repeat(auto-fill,minmax(280px,1fr))] gap-y-2 p-5">
      {shown.map((g) => {
        let h = [...g.id].reduce((s, c) => Math.imul(s ^ c.charCodeAt(0), 16777619), 2166136261);
        const random = () => ((h = Math.imul(h ^ (h >>> 15), 2246822507) ^ Math.imul(h ^ (h >>> 13), 3266489909)) >>> 0) / 4294967296;
        const n = Math.min(g.reports.length, 8);
        const alone = g.reports.length === 1;
        const [cx, cy] = [140, 132];
        const slips = Array.from({ length: n }, (_, k) => {
          const a = -Math.PI / 2 + ((k + 0.5) / n) * Math.PI * 2 + (random() - 0.5) * 0.4;
          const key = `${g.id}:${k}`;
          const fresh = !first && !seen.current!.has(key);
          seen.current!.add(key);
          return { x: alone ? cx : cx + Math.cos(a) * 108, y: alone ? cy : cy + Math.sin(a) * 90, r: (random() - 0.5) * 16, bars: [0.9, 0.6 + random() * 0.35, 0.3 + random() * 0.4], fresh };
        });
        const clue = g.clues[0];
        const label = `${g.reports.length} report${alone ? "" : "s"}${clue ? `, ${CLUES[clue.kind]} ${clue.shown}` : alone ? "" : ", same wording"}`;
        return (
          <button key={g.id} onClick={() => pick(picked === g.id ? null : g.id)} aria-pressed={picked === g.id} aria-label={label}
            className={`relative mx-auto block h-[268px] w-[280px] transition duration-300 ${picked && picked !== g.id ? "opacity-35" : ""} ${picked === g.id ? "scale-105" : ""}`}>
            {slips.map((s, k) => (
              <span key={k} className={`slip ${s.fresh ? "fresh" : ""}`} style={{ left: s.x, top: s.y, "--r": `${s.r}deg` } as React.CSSProperties}>
                {s.bars.map((w, i) => <i key={i} style={{ width: `${w * 100}%` }} />)}
              </span>
            ))}
            {!alone && (
              <>
                <svg aria-hidden className="pointer-events-none absolute inset-0 overflow-visible">
                  {slips.map((s, k) => <path key={k} className="string" d={`M${s.x} ${s.y - 18} Q${(s.x + cx) / 2} ${Math.max(s.y, cy) + 24} ${cx + 2} ${cy - 50}`} />)}
                </svg>
                <span className="sticky text-left" style={{ left: cx, top: cy, "--r": `${(random() - 0.5) * 7}deg` } as React.CSSProperties}>
                  <span className="block text-[1.75rem]">{g.reports.length} reports</span>
                  <span className="mt-1 block text-[1.25rem] break-all">{clue ? <>{CLUES[clue.kind]}<br />{clue.shown}</> : "same wording"}</span>
                  {g.example && <span className="mt-1 block text-[1.1rem] text-[#7a6a2a]">made-up example</span>}
                </span>
                <span className="pin" style={{ left: cx + 2, top: cy - 50 }} />
              </>
            )}
            {slips.map((s, k) => <span key={k} className="pin" style={{ left: s.x, top: s.y - 18 }} />)}
          </button>
        );
      })}
    </div>
  );
}
