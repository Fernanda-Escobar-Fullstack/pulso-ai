import assert from "node:assert/strict";
import test from "node:test";
import { validateFiles } from "../app/lib/files.ts";

const mb = 1048576;
test("accepts browser recorder codecs without pretending to read audio content", () => {
    assert.equal(validateFiles([{ type: "audio/webm;codecs=opus", size: 2000 }]), null);
    assert.equal(validateFiles([{ type: "audio/mp4", size: mb }]), null);
});
test("rejects unsupported and empty attachments before upload", () => {
    assert.match(validateFiles([{ type: "application/pdf", size: 10 }]), /compatibles/);
    assert.match(validateFiles([{ type: "image/png", size: 0 }]), /vacío/);
});
test("enforces combined payload and per-image limits independently", () => {
    assert.match(validateFiles([{ type: "image/png", size: 11 * mb }]), /10 MB/);
    assert.match(validateFiles([{ type: "audio/wav", size: 10 * mb }, { type: "image/jpeg", size: 9 * mb }]), /18 MB/);
    assert.match(validateFiles(Array.from({ length: 5 }, () => ({ type: "image/png", size: 10 }))), /4 archivos/);
    assert.equal(validateFiles([{ type: "image/jpeg", size: 10 * mb }, { type: "audio/mp4", size: 8 * mb }]), null);
});
