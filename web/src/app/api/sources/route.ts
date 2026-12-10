import { isPersona } from "../../../lib/personas";
import { proxySources } from "../../../lib/server";

export async function GET(req: Request) {
  const persona = new URL(req.url).searchParams.get("persona");
  if (!isPersona(persona)) {
    return Response.json({ error: "bad_request", message: "Unknown persona." }, { status: 400 });
  }
  return proxySources(persona);
}
