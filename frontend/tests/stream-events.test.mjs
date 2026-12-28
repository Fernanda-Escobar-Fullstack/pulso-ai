import assert from "node:assert/strict";
import test from "node:test";
import { consumeEvents } from "../app/stream-events.ts";

// Split bytes, including Spanish UTF-8 characters, at arbitrary network boundaries.
function responseFrom(parts) {
  return new Response(new ReadableStream({
    start(controller) {
      for (const part of parts) controller.enqueue(part);
      controller.close();
    },
  }));
}

test("reads fragmented UTF-8, metadata, result, and completion frames", async () => {
  const text = 'event: metadata\r\ndata: {"thread_id":"one"}\r\n\r\nevent: chunk\r\ndata: {"text":"porción"}\r\n\r\nevent: result\r\ndata: {"pending_action":{"id":"preview"}}\r\n\r\nevent: done\r\ndata: {}\r\n\r\n';
  const bytes = new TextEncoder().encode(text);
  const events = [];
  await consumeEvents(responseFrom(Array.from(bytes, (value) => Uint8Array.of(value))), (event) => events.push(event));
  assert.equal(events.length, 4);
  assert.equal(events[1].data.text, "porción");
  assert.equal(events[2].data.pending_action.id, "preview");
});

test("rejects a disconnected stream without a completion event", async () => {
  const response = responseFrom([new TextEncoder().encode('event: chunk\ndata: {"text":"parcial"}\n\n')]);
  await assert.rejects(consumeEvents(response, () => {}), /incompleta/);
});

test("propagates provider errors without treating them as completed replies", async () => {
  const response = responseFrom([new TextEncoder().encode('event: error\ndata: {"message":"Sin cuota"}\n\n')]);
  await assert.rejects(consumeEvents(response, ({ event, data }) => {
    if (event === "error") throw new Error(data.message);
  }), /Sin cuota/);
});

test("rejects malformed frames instead of silently losing the reply", async () => {
  const response = responseFrom([new TextEncoder().encode('event: chunk\ndata: invalid\n\n')]);
  await assert.rejects(consumeEvents(response, () => {}), SyntaxError);
});
