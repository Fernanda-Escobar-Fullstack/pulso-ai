export type StreamEvent = { event: string; data: unknown };

// Decode SSE frames across arbitrary network and UTF-8 boundaries.
export async function consumeEvents(response: Response, onEvent: (event: StreamEvent) => void): Promise<void> {
  if (!response.body) throw new Error("El navegador no recibió la respuesta progresiva.");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  const state = { buffer: "", done: false };
  try {
    while (!state.done) {
      const part = await reader.read();
      state.buffer += decoder.decode(part.value, { stream: !part.done });
      state.buffer = state.buffer.replace(/\r\n/g, "\n");
      if (state.buffer.length > 262144) throw new Error("La respuesta recibida es demasiado grande.");
      const frames = state.buffer.split("\n\n");
      state.buffer = frames.pop() ?? "";
      for (const frame of frames) {
        const lines = frame.split("\n");
        const event = lines.find((line) => line.startsWith("event:"))?.slice(6).trim() ?? "message";
        const raw = lines.filter((line) => line.startsWith("data:")).map((line) => line.slice(5).trimStart()).join("\n");
        if (!raw) continue;
        const data: unknown = JSON.parse(raw);
        onEvent({ event, data });
        if (event === "done") state.done = true;
      }
      if (part.done && !state.done) throw new Error("La conexión se interrumpió. La respuesta quedó incompleta.");
    }
  } finally {
    await reader.cancel().catch(() => undefined);
    reader.releaseLock();
  }
}
