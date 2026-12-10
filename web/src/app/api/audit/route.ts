import { readAudit } from "../../../lib/server";

export async function GET(req: Request) {
  const raw = Number(new URL(req.url).searchParams.get("limit") ?? 20);
  const limit = Number.isFinite(raw) ? Math.min(Math.max(Math.trunc(raw), 1), 200) : 20;
  return Response.json(await readAudit(limit));
}
