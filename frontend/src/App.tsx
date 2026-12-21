import { type FormEvent, type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { call, type Group, type Me, Problem, type Result, type Sign } from "./api";
import Board from "./Board";
import Paper from "./Paper";

const EXAMPLE = {
  text: "Hi Nitin,\n\nThanks for doing the chat interview on Tuesday. The team loved your answers, and we'd like to have you as a Data Analyst Intern at Amazon: $32 per hour, 20 hours a week, remote.\n\nYou'll need a work laptop before you start on January 11. We'll send you a check to cover it. Once you deposit it, please pay our laptop vendor, who will ship it to you ready to use.\n\nWelcome to the team!\n\nRachel Moore\nUniversity Recruiting",
  sender: "rachel.moore@amazon-careers-hr.com",
};
const HEADLINES = { scam: "This looks like a scam", careful: "Be careful with this one", clear: "No warning signs found", unsure: "We can't tell" };
const KINDS: Record<string, string> = {
  pay_first: "Asks you to pay", fake_check: "Fake check", task_scam: "Paid to like and rate", reshipping: "Reshipping packages", money_mule: "Moving stolen money", bank_login: "Wants your bank login", look_alike: "Copies a real company", brand_new_site: "Brand-new website", chat_app: "Chat app interview", easy_money: "Easy money", secret_info: "Wants private details", private_mail: "Pretends to be a company", no_interview: "Hired without an interview",
};
const CLUES: Record<string, string> = { phone: "phone number", email: "email address", site: "website", chat: "chat name" };
const s = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;

export default function App() {
  const column = useRef<HTMLElement>(null);
  const [view, setView] = useState<"check" | "shoal">("check");
  const [text, setText] = useState("");
  const [sender, setSender] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState("");
  const [me, setMe] = useState<Me>({ name: null, reports: 0 });
  const [door, setDoor] = useState<"" | "sign-in" | "account">("");
  const [sent, setSent] = useState("");
  const [groups, setGroups] = useState<Group[] | null>(null);
  const [picked, setPicked] = useState<string | null>(null);
  const [only, setOnly] = useState(-1);

  useEffect(() => {
    call<Me>("me").then(setMe, () => {});
  }, []);

  // The board is live: a new report is pinned up for everyone who's looking
  useEffect(() => {
    if (view !== "shoal") return;
    call<Group[]>("web").then(setGroups, (e: Problem) => setError(e.message));
    const live = new EventSource("/api/web/live");
    live.onmessage = (e) => setGroups(JSON.parse(e.data));
    return () => live.close();
  }, [view]);

  const go = useCallback((to: "check" | "shoal") => { setView(to); setPicked(null); setError(""); setDoor(""); scrollTo(0, 0); }, []);

  async function check(message = text, from = sender) {
    if (!message.trim() || busy) return;
    setBusy(true);
    setError("");
    setSent("");
    setOnly(-1);
    const started = Date.now();
    try {
      const r = await call<Result>("check", { text: message, sender: from });
      await new Promise((done) => setTimeout(done, Math.max(0, 1500 - (Date.now() - started))));
      setResult(r);
      scrollTo(0, 0);
      column.current?.scrollTo(0, 0);
    } catch (e) {
      setError((e as Problem).message);
    }
    setBusy(false);
  }

  function again() {
    setResult(null);
    setText("");
    setSender("");
    setSent("");
    setDoor("");
    setOnly(-1);
  }

  async function report() {
    if (!me.name) return setDoor("sign-in");
    setBusy(true);
    try {
      const r = await call<{ new: boolean }>("reports", { text, sender });
      setSent(r.new ? "Thanks! Your report is in." : "You already reported this one.");
      setMe({ ...me, reports: me.reports + (r.new ? 1 : 0) });
    } catch (e) {
      if ((e as Problem).status === 401) { setMe({ name: null, reports: 0 }); setDoor("sign-in"); } else setSent((e as Problem).message);
    }
    setBusy(false);
  }

  const chosen = groups?.find((g) => g.id === picked);

  return (
    <div className="min-h-dvh lg:h-dvh lg:overflow-hidden">
      <header className="relative z-20 flex items-center gap-1 px-3 pt-3 font-semibold sm:px-8 lg:absolute lg:inset-x-0 lg:top-0 lg:px-12 lg:pt-6">
        <Tab on={view === "check"} onClick={() => go("check")}>Check<span className="max-sm:hidden"> a message</span></Tab>
        <Tab on={view === "shoal"} onClick={() => go("shoal")}><span className="max-sm:hidden">Linked scammers</span><span className="sm:hidden">Scammers</span></Tab>
        <button onClick={() => setDoor(door ? "" : me.name ? "account" : "sign-in")} aria-expanded={!!door} className="ml-auto min-h-11 truncate px-3 whitespace-nowrap hover:underline">{me.name ?? "Sign in"}</button>
      </header>

      <div className="flex flex-col lg:grid lg:h-full lg:grid-cols-[minmax(0,44fr)_minmax(0,56fr)]">
        <section className="flex justify-center px-4 pt-5 pb-3 sm:px-8 lg:order-last lg:h-full lg:overflow-y-auto lg:px-12 lg:pt-24 lg:pb-12 [&>*]:my-auto">
          {view === "shoal" ? <Board groups={groups} picked={picked} pick={setPicked} /> : <Paper text={text} sender={sender} result={result} checking={busy} only={only} />}
        </section>

        <main ref={column} className="px-5 pt-6 pb-10 sm:px-10 lg:mt-20 lg:flex lg:h-[calc(100%-5rem)] lg:flex-col lg:overflow-y-auto lg:pt-8 lg:pb-12 lg:pl-15 [&>*]:shrink-0">
          {door ? (
            <Door me={me} close={() => setDoor("")} changed={(m) => { setMe(m); setDoor(""); }} reporting={!!result} />
          ) : view === "shoal" ? (
            <Shoal groups={groups} chosen={chosen} error={error} pick={setPicked} />
          ) : result ? (
            <Answer r={result} busy={busy} sent={sent} report={report} again={again} see={() => go("shoal")} only={setOnly} />
          ) : (
            <form className="lg:my-auto" onSubmit={(e) => { e.preventDefault(); void check(); }}>
              <h1 className="text-[clamp(2.7rem,5.6vw,5.6rem)] leading-[0.9] font-extrabold tracking-[-0.035em]">Is this job real?</h1>
              <p className="mt-4 max-w-[44ch] text-lg leading-snug text-soft">Paste the message you got. We'll check who sent it, mark the proof for every warning, and tell you what to do next.</p>
              <label className="mt-6 block font-semibold" htmlFor="text">The message</label>
              <textarea id="text" value={text} onChange={(e) => setText(e.target.value)} maxLength={8000} rows={5} className="mt-1.5 block w-full max-w-160 resize-y rounded-xl border-2 border-line bg-felt/80 px-4 py-3 text-lg leading-snug" />
              <label className="mt-3 block font-semibold" htmlFor="sender">Sender's email or number, if you have it</label>
              <input id="sender" value={sender} onChange={(e) => setSender(e.target.value)} maxLength={200} autoComplete="off" className="mt-1.5 block min-h-12 w-full max-w-160 rounded-xl border-2 border-line bg-felt/80 px-4 text-lg" />
              <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-2">
                <button disabled={busy || !text.trim()} className="min-h-13 rounded-xl bg-marker px-7 text-xl font-bold text-ink transition-opacity disabled:opacity-55">{busy ? "Checking" : "Check it"}</button>
                <button type="button" disabled={busy} onClick={() => { setText(EXAMPLE.text); setSender(EXAMPLE.sender); void check(EXAMPLE.text, EXAMPLE.sender); }} className="min-h-11 text-lg font-semibold underline decoration-marker decoration-2 underline-offset-4">Try an example</button>
              </div>
              {error && <p role="alert" className="mt-3 text-lg text-bite">{error}</p>}
              <p className="mt-5 max-w-[56ch] leading-snug text-soft">We don't save what you paste. An AI from Groq reads it after we remove phone numbers and email names, so leave out anything else private.</p>
            </form>
          )}
        </main>
      </div>
    </div>
  );
}

function Tab({ on, onClick, children }: { on: boolean; onClick: () => void; children: ReactNode }) {
  return <button onClick={onClick} aria-current={on ? "page" : undefined} className={`min-h-11 rounded-lg px-3 whitespace-nowrap ${on ? "underline decoration-marker decoration-3 underline-offset-8" : "text-soft hover:text-white"}`}>{children}</button>;
}

function Answer({ r, busy, sent, report, again, see, only }: { r: Result; busy: boolean; sent: string; report: () => void; again: () => void; see: () => void; only: (i: number) => void }) {
  const title = useRef<HTMLHeadingElement>(null);
  const [chosen, choose] = useState(-1);
  const pick = (i: number) => { choose(i); only(i); };
  useEffect(() => title.current?.focus({ preventScroll: true }), []);
  const worrying = r.verdict === "scam" || r.verdict === "careful";
  return (
    <div className="max-w-160 lg:my-auto">
      <h1 ref={title} tabIndex={-1} className="text-[clamp(2.4rem,4.4vw,4.4rem)] leading-[0.94] font-extrabold tracking-[-0.03em] text-balance outline-none">{HEADLINES[r.verdict]}</h1>
      {r.verdict === "clear" && <p className="mt-3 text-lg leading-snug text-soft">That doesn't prove it's real. Careful scammers leave few signs.</p>}

      <h2 className="mt-5 text-xl font-bold">What to do now</h2>
      <ul className="mt-1 list-disc space-y-1 pl-5 text-lg leading-snug marker:text-marker">{r.next.map((n) => <li key={n}>{n}</li>)}</ul>

      {r.signs.length > 0 && (
        <>
          <h2 className="mt-6 text-xl font-bold">{s(r.signs.length, "warning sign")}</h2>
          <p className="mt-1 leading-snug text-soft max-lg:hidden">Point at a warning to find it on the page.</p>
          <ul className="mt-2 space-y-2" onPointerLeave={(e) => e.pointerType === "mouse" && pick(-1)}>
            {r.signs.map((x, i) => (
              <li key={x.kind} onPointerEnter={(e) => e.pointerType === "mouse" && pick(i)} onClick={(e) => (e.target as HTMLElement).tagName !== "A" && pick(chosen === i ? -1 : i)}
                className={`-mx-3 rounded-xl px-3 py-1.5 transition-colors ${chosen === i ? "bg-felt" : ""}`}>
                <Warning x={x} />
              </li>
            ))}
          </ul>
        </>
      )}
      <Notes title="What checked out" items={r.facts} />
      <Notes title="What we couldn't check" items={r.missing} />

      <div className="mt-7 flex flex-wrap items-center gap-x-5 gap-y-2">
        {worrying && !sent && <button onClick={report} disabled={busy} className="min-h-12 rounded-xl bg-marker px-5 text-lg font-bold text-ink disabled:opacity-55">Report it to warn others</button>}
        {sent && <p role="status" className="text-lg font-semibold">{sent} <button onClick={see} className="min-h-11 underline decoration-marker decoration-2 underline-offset-4">See linked scammers</button></p>}
        <button onClick={again} className="min-h-11 text-lg font-semibold underline decoration-marker decoration-2 underline-offset-4">Check another message</button>
      </div>
      {worrying && !sent && <p className="mt-2 leading-snug text-soft">A report saves scrambled clues about the sender, not your message.</p>}
    </div>
  );
}

function Warning({ x }: { x: Sign }) {
  return (
    <>
      <h3 className={`text-lg leading-tight font-bold ${x.points >= 4 ? "text-bite" : "text-marker"}`}>{x.title}</h3>
      {x.proof && <p className="mt-1 w-fit rounded-md bg-marker px-2.5 py-1 leading-snug font-medium text-ink">{x.by === "lookup" || x.by === "reports" ? x.proof : `“${x.proof}”`}</p>}
      <p className="mt-1 leading-snug text-soft">
        {x.by === "ai" && "The AI noticed this. "}{x.why}
        {x.source && <> <a href={x.source} target="_blank" rel="noreferrer" className="whitespace-nowrap text-white underline underline-offset-3">FTC advice</a></>}
      </p>
    </>
  );
}

function Notes({ title, items }: { title: string; items: string[] }) {
  if (!items.length) return null;
  return (
    <>
      <h2 className="mt-6 text-xl font-bold">{title}</h2>
      <ul className="mt-1 space-y-1 leading-snug text-soft">{items.map((i) => <li key={i}>{i}</li>)}</ul>
    </>
  );
}

function Shoal({ groups, chosen, error, pick }: { groups: Group[] | null; chosen?: Group; error: string; pick: (id: string | null) => void }) {
  if (error) return <p role="alert" className="text-lg text-bite lg:my-auto">{error}</p>;
  if (!groups) return <p className="text-lg text-soft lg:my-auto">Loading reports</p>;
  const real = groups.filter((g) => !g.example);
  if (chosen) {
    const day = (t: number) => new Date(t * 1000).toLocaleDateString("en-US", { month: "long", day: "numeric" });
    return (
      <div className="max-w-130 lg:my-auto">
        <h1 className="text-[clamp(2.2rem,3.8vw,3.8rem)] leading-[0.96] font-extrabold tracking-[-0.03em] text-balance">{KINDS[chosen.kind] ?? "Suspicious job"}</h1>
        {chosen.example && <p className="mt-3 w-fit rounded-md bg-marker px-2.5 py-1 font-semibold text-ink">Made-up example</p>}
        <p className="mt-3 text-xl leading-snug">{s(chosen.reports.length, "message")} from {chosen.people === 1 ? "one person" : `${chosen.people} people`}, between {day(Math.min(...chosen.reports))} and {day(Math.max(...chosen.reports))}.</p>
        {chosen.clues.length > 0 && (
          <>
            <h2 className="mt-5 text-xl font-bold">How we know it's the same sender</h2>
            <ul className="mt-1 space-y-1 text-lg leading-snug text-soft">{chosen.clues.map((c) => <li key={c.kind + c.shown}>{c.n} messages used the {CLUES[c.kind]} <span className="font-semibold whitespace-nowrap text-white">{c.shown}</span></li>)}</ul>
          </>
        )}
        <button onClick={() => pick(null)} className="mt-5 min-h-11 text-lg font-semibold underline decoration-marker decoration-2 underline-offset-4">Show everyone</button>
      </div>
    );
  }
  return (
    <div className="max-w-130 lg:my-auto">
      <h1 className="text-[clamp(2.4rem,4.4vw,4.4rem)] leading-[0.94] font-extrabold tracking-[-0.03em] text-balance">Every scam leaves a trail</h1>
      <p className="mt-4 text-lg leading-snug text-soft">Each slip of paper is a message someone reported. Red string ties together messages that share a phone number, an address or the same wording.</p>
      <p className="mt-4 text-xl leading-snug font-semibold" aria-live="polite">{real.length ? `${s(real.reduce((n, g) => n + g.reports.length, 0), "real report")} so far.` : "No real reports yet. These are made-up examples."}</p>
      <p className="mt-2 text-lg leading-snug text-soft">Pick a group to see what links it. New reports are pinned up here as they come in.</p>
    </div>
  );
}

function Door({ me, close, changed, reporting }: { me: Me; close: () => void; changed: (m: Me) => void; reporting: boolean }) {
  const [joining, setJoining] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [sure, setSure] = useState(false);
  const run = async (job: () => Promise<unknown>) => {
    setBusy(true);
    setError("");
    try { await job(); changed(await call<Me>("me")); } catch (e) { setError((e as Problem).message); }
    setBusy(false);
  };
  const back = <button type="button" onClick={close} className="min-h-11 text-lg font-semibold underline decoration-marker decoration-2 underline-offset-4">Go back</button>;
  if (me.name)
    return (
      <div className="max-w-120 lg:my-auto">
        <h1 className="text-[clamp(2.2rem,3.8vw,3.8rem)] leading-none font-extrabold tracking-[-0.03em] break-words">{me.name}</h1>
        <p className="mt-3 text-lg text-soft">You've reported {s(me.reports, "message")}.</p>
        <div className="mt-5 flex flex-wrap gap-x-5 gap-y-2">
          <button disabled={busy} onClick={() => run(() => call("logout", {}))} className="min-h-12 rounded-xl bg-marker px-5 text-lg font-bold text-ink">Sign out</button>
          <button disabled={busy} onClick={() => (sure ? run(() => call("me", undefined, "DELETE")) : setSure(true))} className="min-h-11 text-lg font-semibold text-bite underline underline-offset-4">{sure ? "Yes, delete my account and reports" : "Delete my account"}</button>
          {back}
        </div>
        {error && <p role="alert" className="mt-3 text-lg text-bite">{error}</p>}
      </div>
    );
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    void run(() => call(joining ? "join" : "login", { name: f.get("name"), password: f.get("password") }));
  };
  const box = "mt-1.5 block min-h-12 w-full rounded-xl border-2 border-line bg-felt/80 px-4 text-lg";
  return (
    <form onSubmit={submit} className="max-w-110 lg:my-auto">
      <h1 className="text-[clamp(2.2rem,3.8vw,3.8rem)] leading-none font-extrabold tracking-[-0.03em]">{joining ? "Create an account" : "Sign in"}</h1>
      <p className="mt-3 text-lg leading-snug text-soft">{reporting ? "Reports need an account, so one person can't report the same sender a hundred times." : "You only need an account to report messages. Checking is open to everyone."}</p>
      <label className="mt-5 block font-semibold" htmlFor="name">Name</label>
      <input id="name" name="name" required autoComplete="username" autoCapitalize="none" className={box} />
      <label className="mt-3 block font-semibold" htmlFor="password">Password{joining && ", at least 10 characters"}</label>
      <input id="password" name="password" type="password" required autoComplete={joining ? "new-password" : "current-password"} className={box} />
      {joining && <p className="mt-2 leading-snug text-soft">We don't ask for your email, so a lost password can't be reset.</p>}
      {error && <p role="alert" className="mt-3 text-lg text-bite">{error}</p>}
      <div className="mt-5 flex flex-wrap items-center gap-x-5 gap-y-2">
        <button disabled={busy} className="min-h-12 rounded-xl bg-marker px-5 text-lg font-bold text-ink disabled:opacity-55">{joining ? "Create account" : "Sign in"}</button>
        <button type="button" onClick={() => { setJoining(!joining); setError(""); }} className="min-h-11 text-lg font-semibold underline decoration-marker decoration-2 underline-offset-4">{joining ? "I have an account" : "I'm new here"}</button>
        {back}
      </div>
    </form>
  );
}
