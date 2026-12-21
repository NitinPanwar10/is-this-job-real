import { useLayoutEffect, useRef } from "react";
import type { Result, Sign } from "./api";

const STAMPS = { scam: ["Likely scam", "#bd2229"], careful: ["Be careful", "#b9650f"], clear: ["No warning signs", "#2a6a58"], unsure: ["Can't tell", "#59616a"] } as const;
/** What a person checking it would scribble in the margin. */
const NOTES: Record<string, string> = {
  pay_first: "they want money first!", fake_check: "fake check trick", task_scam: "paid to click = task scam", reshipping: "reshipping, not a job", money_mule: "moving stolen money",
  bank_login: "never give a bank login", look_alike: "not the real company's site", brand_new_site: "website is days old", new_site: "very new website", secret_info: "too early for this info",
  chat_app: "why a chat app?", no_interview: "no interview??", easy_money: "too good to be true", private_mail: "free email, not a company one", wrong_site: "not their website",
  reported: "others reported this sender", unexpected: "you never applied", hurry: "rushing you", no_name: "doesn't know your name", hidden_link: "hidden link", reply_yes: "don't reply YES",
};
/** An interview held by chat gets its own note, because there was one, just not a real one. */
const noteFor = (x: Sign) => (x.kind === "no_interview" && !/^(no|without)\b/i.test(x.proof) && /interview/i.test(x.proof) ? "only by chat?" : (NOTES[x.kind] ?? x.title));
const STEP = 0.55;

const escape = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
function find(doc: string, words: string): [number, number] | null {
  const parts = words.trim().split(/\s+/).filter(Boolean).map(escape);
  const m = parts.length ? new RegExp(parts.join("\\s+"), "i").exec(doc) : null;
  return m ? [m.index, m.index + m[0].length] : null;
}
/** The words on the page that a warning points at, and whether to highlight them or circle them. */
function target(x: Sign) {
  if (x.by === "rule" || x.by === "ai") return { words: x.proof, circle: false };
  const first = x.proof.split(/[ ,]/)[0];
  return /[.@]/.test(first) ? { words: first, circle: true } : null;
}

/** Long messages are printed with the start and the parts that matter. */
function shorten(text: string, signs: Sign[]) {
  const body = text.replace(/\r/g, "").trim();
  if (body.length <= 800) return body;
  const parts = [body.slice(0, body.lastIndexOf(" ", 380))];
  let last = parts[0].length;
  const spots = signs.map(target).flatMap((t) => (t && find(body, t.words)) || []);
  for (let i = 0; i < spots.length; i += 2) {
    const [from, to] = [Math.max(last, body.lastIndexOf(" ", spots[i] - 110) + 1), Math.min(body.length, body.indexOf(" ", spots[i + 1] + 110) >>> 0)];
    if (spots[i] >= last && to > from) { parts.push(body.slice(from, to)); last = to; }
  }
  return parts.join("\n[…]\n");
}

const loop = (cx: number, cy: number, rx: number, ry: number) =>
  Array.from({ length: 30 }, (_, k) => {
    const a = -2.5 + (k / 29) * Math.PI * 2.2;
    const r = 1 + 0.07 * Math.sin(k * 1.9);
    return `${k ? "L" : "M"}${(cx + Math.cos(a) * rx * r).toFixed(1)} ${(cy + Math.sin(a) * ry * r).toFixed(1)}`;
  }).join("");

export default function Paper({ text, sender, result, checking, only }: { text: string; sender: string; result: Result | null; checking: boolean; only: number }) {
  const sheet = useRef<HTMLDivElement>(null);
  const signs = result?.signs ?? [];
  const head = `From: ${sender.trim() || "(sender not given)"}`;
  const body = shorten(text, signs);
  const doc = `${head}\n${body}`;

  // Each warning marks the first place its words appear
  const marks: { start: number; end: number; sign: number; circle: boolean }[] = [];
  signs.forEach((x, sign) => {
    const t = target(x);
    const at = t && find(doc, t.words);
    if (at && !marks.some((m) => at[0] < m.end && at[1] > m.start)) marks.push({ start: at[0], end: at[1], sign, circle: t.circle });
  });
  marks.sort((a, b) => a.start - b.start);
  const delay = (k: number) => `${0.35 + k * STEP}s`;
  const rest = signs.filter((_, i) => !marks.some((m) => m.sign === i)).map(noteFor);
  const stampAt = result ? 0.4 + (result.verdict === "scam" || result.verdict === "careful" ? marks.length * STEP + (rest.length ? STEP : 0) + 0.3 : 0) : 0;

  const piece = (from: number, to: number) => {
    const out: React.ReactNode[] = [];
    let at = from;
    marks.forEach((m, k) => {
      if (m.start < from || m.start >= to) return;
      out.push(doc.slice(at, m.start));
      out.push(<mark key={m.start} data-sign={m.sign} className={m.circle ? "" : "hi"} style={{ "--delay": delay(k) } as React.CSSProperties}>{doc.slice(m.start, m.end)}</mark>);
      at = m.end;
    });
    out.push(doc.slice(at, to));
    return out;
  };

  // Margin notes go next to the words they're about, with an arrow, and never on top of each other
  useLayoutEffect(() => {
    const page = sheet.current;
    if (!page) return;
    if (!result) {
      page.querySelector("svg")!.innerHTML = ""; // a new message starts clean
      page.style.minHeight = "";
      return;
    }
    const place = () => {
      const svg = page.querySelector("svg")!;
      const margin = page.querySelector<HTMLElement>(".margin")!;
      let below = 0;
      let ink = "";
      page.querySelectorAll<HTMLElement>(".note[data-sign]").forEach((note) => {
        const mark = page.querySelector<HTMLElement>(`mark[data-sign="${note.dataset.sign}"]`);
        if (!mark) return;
        const first = mark.getClientRects()[0];
        const line = parseFloat(getComputedStyle(mark).lineHeight) || 20;
        const top = Math.max(mark.offsetTop - 8, below);
        const left = margin.offsetLeft + 16;
        Object.assign(note.style, { top: `${top}px`, left: `${left}px` });
        below = top + note.offsetHeight + 10;
        const [x1, y1, x2, y2] = [left - 6, top + 12, mark.offsetLeft + (first?.width ?? 0) + 4, mark.offsetTop + line * (mark.classList.contains("hi") ? 0.94 : 0.5)]; // under the words, not through them
        const bend = Math.max(x2, margin.offsetLeft - 8); // drop down in the margin, then run flat to the words
        const style = `style="--delay:${note.style.getPropertyValue("--delay")}" data-sign="${note.dataset.sign}" pathLength="1"`;
        ink += `<path class="ink" ${style} d="M${x1} ${y1} C${x1 - 12} ${y1} ${bend + 12} ${y2} ${bend} ${y2} L${x2} ${y2}"/>`;
        if (mark.classList.contains("hi")) return;
        const w = (first?.width ?? 40) / 2 + 9;
        ink += `<path class="ink" ${style} d="${loop(mark.offsetLeft + w - 9, mark.offsetTop + line / 2, w, line / 2 + 5)}"/>`;
      });
      svg.innerHTML = ink;
      page.style.minHeight = `${Math.max(innerWidth < 640 ? 230 : 420, below + 90)}px`;
    };
    place();
    const watch = new ResizeObserver(place);
    watch.observe(page);
    document.fonts.ready.then(place);
    return () => watch.disconnect();
  }, [doc, result]);

  const size = body.length < 160 ? "1.25rem" : body.length < 450 ? "1.05rem" : "0.92rem";
  const stamp = result && STAMPS[result.verdict];
  return (
    <div ref={sheet} className={`sheet ${result ? "jolt" : ""}`} data-only={only >= 0 ? only : undefined} style={{ "--jolt": `${stampAt}s` } as React.CSSProperties} aria-label="The message, as a printout">
      {only >= 0 && <style>{`.sheet [data-sign]:not([data-sign="${only}"]) { opacity: .22 }`}</style>}
      <div className="font-type text-[0.82rem] leading-snug text-[#5d584c]">
        <p className="w-[66%] wrap-anywhere">{piece(0, head.length)}</p>
        <p>Date: {new Date().toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" })}</p>
      </div>
      <hr className="my-4 border-[#cfc9ba]" />
      <div className="flex">
        <div className="w-[66%] font-type leading-[1.55] whitespace-pre-wrap" style={{ fontSize: `min(${size}, 4.1vw)` }}>
          {text.trim() ? piece(head.length + 1, doc.length) : <span className="blank">Your message shows up here as you type it.</span>}
        </div>
        <div className="margin w-[34%]" />
      </div>
      {marks.map((m, k) => (
        <p key={m.start} className="note" data-sign={m.sign} style={{ "--delay": `${0.35 + k * STEP + 0.3}s` } as React.CSSProperties}>{noteFor(signs[m.sign])}</p>
      ))}
      {result && rest.length > 0 && (result.verdict === "scam" || result.verdict === "careful") && (
        <p className="note also" style={{ "--delay": delay(marks.length) } as React.CSSProperties}>Also: {rest.join(", ")}</p>
      )}
      <svg aria-hidden className="pointer-events-none absolute inset-0 size-full overflow-visible" />
      {checking && <div className="scan" aria-hidden />}
      {stamp && <p className="stamp" style={{ color: stamp[1], "--delay": `${stampAt}s` } as React.CSSProperties}>{stamp[0]}</p>}
    </div>
  );
}
