import assert from "node:assert/strict";
import test from "node:test";
import { nextVisibleText } from "../app/lib/progressive-text.ts";

test("reveals received bursts incrementally without inventing text", () => {
    const target = "¿Deseas registrar estas ventas del 13 de diciembre?";
    const first = nextVisibleText("", target);
    assert.ok(first.length > 0 && first.length < target.length);
    const complete = Array.from({ length: 100 }).reduce((shown) => {
        const next = nextVisibleText(shown, target);
        assert.ok(target.startsWith(next));
        assert.ok(shown === target || next.length > shown.length);
        return next;
    }, first);
    assert.equal(complete, target);
});
test("replaces progress with validated final text without retaining old words", () => {
    const target = "¿Deseas registrar la venta?";
    const shown = nextVisibleText("Estoy revisando los datos", target);
    assert.ok(target.startsWith(shown));
    assert.equal(nextVisibleText("Hola", "Hola"), "Hola");
    assert.equal(nextVisibleText("", "🍔"), "🍔");
});
