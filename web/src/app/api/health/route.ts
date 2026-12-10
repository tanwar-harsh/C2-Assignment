import { proxyHealth } from "../../../lib/server";

export async function GET() {
  return proxyHealth();
}
