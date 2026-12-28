import type { IncomingMessage, ServerResponse } from "node:http";

// The parts of Vercel's Node.js request and response that these handlers use.
export type VercelRequest = IncomingMessage;
export type VercelResponse = ServerResponse & {
  status(code: number): VercelResponse;
  json(body: unknown): VercelResponse;
  send(body: string): VercelResponse;
};
