import { describe, expect, it } from "vitest";
import { appendToken, removeToken, splitTokens, tokenIds } from "../src/lib/tokens";

const A = "019a0000-0000-7000-8000-0000000000a1";
const B = "019a0000-0000-7000-8000-0000000000b7";

describe("image tokens", () => {
  it("finds each token once, in order, and nothing that isn't a uuid token", () => {
    const text = `see ![](image:${B}) and ![](image:${A}) again ![](image:${B}) ![](image:nope) ![x](http://a/b.png)`;
    expect(tokenIds(text)).toEqual([B, A]);
  });

  it("splits text around tokens, and adds and removes them on their own lines", () => {
    const text = appendToken("Photos:", A);
    expect(text).toBe(`Photos:\n![](image:${A})`);
    expect(splitTokens(`${text}\nafter`)).toEqual([
      { kind: "text", text: "Photos:\n" },
      { kind: "image", id: A },
      { kind: "text", text: "\nafter" },
    ]);
    expect(removeToken(text, A)).toBe("Photos:");
  });
});
