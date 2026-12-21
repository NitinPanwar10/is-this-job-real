export type Verdict = "scam" | "careful" | "clear" | "unsure";
export type Sign = { kind: string; title: string; why: string; points: number; proof: string; source: string; by: "rule" | "lookup" | "reports" | "ai" };
export type Result = { verdict: Verdict; signs: Sign[]; facts: string[]; missing: string[]; next: string[] };
export type Group = { id: string; kind: string; reports: number[]; people: number; example: boolean; clues: { kind: string; shown: string; n: number }[] };
export type Me = { name: string | null; reports: number };

export class Problem extends Error {
  status: number;
  constructor(message: string, status: number) { super(message); this.status = status; }
}

export async function call<T>(path: string, body?: object, method = body ? "POST" : "GET"): Promise<T> {
  let r: Response;
  try {
    r = await fetch(`/api/${path}`, { method, ...(body && { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }) });
  } catch {
    throw new Problem("The server can't be reached. Check your connection and try again.", 0);
  }
  const data = await r.json().catch(() => null);
  if (!r.ok) throw new Problem(typeof data?.detail === "string" ? data.detail : r.status >= 500 ? "The server is waking up or busy. Try again in a minute." : "That didn't work. Check what you entered.", r.status);
  return data as T;
}
