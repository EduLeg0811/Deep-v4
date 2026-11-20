import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { follow } from "./api";

class FakeES {
  static all: FakeES[] = [];
  onmessage: ((ev: { data: string }) => void) | null = null;
  onerror: (() => void) | null = null;
  closed = false;
  constructor(public url: string) {
    FakeES.all.push(this);
  }
  addEventListener() {}
  close() {
    this.closed = true;
  }
}

function serve(status: string) {
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ id: "x", status }), { status: 200 })));
}

describe("follow", () => {
  beforeEach(() => {
    FakeES.all = [];
    vi.useFakeTimers();
    vi.stubGlobal("EventSource", FakeES);
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("reconecta depois de uma queda enquanto a pesquisa roda", async () => {
    serve("running");
    const onEnd = vi.fn();
    follow("x", () => {}, onEnd);
    FakeES.all[0].onerror?.();
    await vi.advanceTimersByTimeAsync(1500);
    expect(FakeES.all).toHaveLength(2);
    expect(onEnd).not.toHaveBeenCalled();
  });

  it("encerra se a pesquisa já terminou", async () => {
    serve("done");
    const onEnd = vi.fn();
    const onUpdate = vi.fn();
    follow("x", onUpdate, onEnd);
    FakeES.all[0].onerror?.();
    await vi.advanceTimersByTimeAsync(1500);
    expect(FakeES.all).toHaveLength(1);
    expect(onUpdate).toHaveBeenCalledWith({ id: "x", status: "done" });
    expect(onEnd).toHaveBeenCalledOnce();
  });

  it("parar a escuta cancela a reconexão", async () => {
    serve("running");
    const stop = follow("x", () => {}, vi.fn());
    FakeES.all[0].onerror?.();
    await vi.advanceTimersByTimeAsync(0);
    stop();
    await vi.advanceTimersByTimeAsync(5000);
    expect(FakeES.all).toHaveLength(1);
  });

  it("retenta depois de uma falha transitória do GET e entrega o resultado terminal", async () => {
    const get = vi.fn()
      .mockRejectedValueOnce(new Error("rede"))
      .mockResolvedValueOnce(new Response(JSON.stringify({ id: "x", status: "done" }), { status: 200 }));
    vi.stubGlobal("fetch", get);
    const onUpdate = vi.fn();
    const onEnd = vi.fn();
    follow("x", onUpdate, onEnd);
    FakeES.all[0].onerror?.();
    await vi.advanceTimersByTimeAsync(1000);
    expect(onEnd).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(2000);
    expect(onUpdate).toHaveBeenCalledWith({ id: "x", status: "done" });
    expect(onEnd).toHaveBeenCalledOnce();
  });

});
