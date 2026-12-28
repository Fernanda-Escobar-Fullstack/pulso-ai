import test from "node:test";
import assert from "node:assert/strict";
import { Api } from "../app/lib/api.ts";

function server() {
    const stored = new Map();
    globalThis.sessionStorage = {
        getItem: (key) => stored.get(key) ?? null,
        setItem: (key, value) => stored.set(key, value),
        removeItem: (key) => stored.delete(key),
    };
    const used = new Set();
    const state = { previews: 0, writes: 0, breakBody: false };
    globalThis.fetch = async (url, options) => {
        if (url.endsWith("/manual-actions/preview")) {
            state.previews++;
            await Promise.resolve();
            return Response.json({ confirmation_id: `receipt-${state.previews}` });
        }
        const receipt = options.headers.get("X-Pulso-Confirmation");
        assert.ok(receipt);
        if (used.has(receipt)) return Response.json({ error: { message: "Esta operación ya se guardó." } }, { status: 409 });
        used.add(receipt);
        state.writes++;
        return state.breakBody ? new Response('{"id":', { status: 201 }) : Response.json({ id: "record" }, { status: 201 });
    };
    return state;
}

test("concurrent manual submissions share one receipt", async () => {
    const previous = globalThis.fetch;
    try {
        const state = server();
        const api = new Api("test-only-token", "business");
        const results = await Promise.allSettled([api.save(`${api.root}/sales`, { lines: [] }), api.save(`${api.root}/sales`, { lines: [] })]);
        assert.equal(state.previews, 1);
        assert.equal(state.writes, 1);
        assert.equal(results.filter((result) => result.status === "fulfilled").length, 2);
    } finally {
        globalThis.fetch = previous;
    }
});

test("an unreadable success body retains the receipt across client restoration", async () => {
    const previous = globalThis.fetch;
    try {
        const state = server();
        state.breakBody = true;
        const first = new Api("test-only-token", "business");
        await assert.rejects(first.save(`${first.root}/expenses`, { amount: "10" }));
        const restored = new Api("test-only-token", "business");
        await assert.rejects(restored.save(`${restored.root}/expenses`, { amount: "10" }), /ya se guardó/);
        assert.equal(state.previews, 1);
        assert.equal(state.writes, 1);
    } finally {
        globalThis.fetch = previous;
    }
});
