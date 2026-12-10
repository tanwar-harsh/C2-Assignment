import { isPersona } from "../../../lib/personas";
import { proxyAsk } from "../../../lib/server";

export async function POST(req: Request) {
  let body: { persona?: unknown; question?: unknown };
  try {
    body = await req.json();
  } catch {
    return Response.json({ error: "bad_request", message: "Invalid JSON body." }, { status: 400 });
  }
  if (!isPersona(body.persona) || typeof body.question !== "string") {
    return Response.json(
      { error: "bad_request", message: "Expected persona and question." },
      { status: 400 },
    );
  }
  return proxyAsk(body.persona, body.question);
}
