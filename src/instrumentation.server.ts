import { NodeSDK } from "@opentelemetry/sdk-node";
import { LangfuseSpanProcessor } from "@langfuse/otel";
import { LANGFUSE_BASE_URL, LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY } from "$env/static/private";

export const langfuseSpanProcessor = new LangfuseSpanProcessor({
  publicKey: LANGFUSE_PUBLIC_KEY,
  secretKey: LANGFUSE_SECRET_KEY,
  baseUrl: LANGFUSE_BASE_URL,
});

export const sdk = new NodeSDK({
  spanProcessors: [langfuseSpanProcessor],
});

console.log('Starting SDK');
sdk.start();