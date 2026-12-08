// Found by the F-02 browser test: the report showed "Spec_26-23-00_LV_Switchgear.pdf" as
// "Spec" + italic "26-23-00" + "LV_Switchgear.pdf" - underscores INSIDE a word were read as italics.
import { describe, expect, it } from "vitest";
import { inlineTokens } from "./inlineMarkdown";

describe("inlineTokens", () => {
  it("keeps underscores inside a word (file names) as plain text", () => {
    expect(inlineTokens("Spec_26-23-00_LV_Switchgear.pdf, p.1")).toEqual([
      { kind: "text", text: "Spec_26-23-00_LV_Switchgear.pdf, p.1" },
    ]);
  });
  it("still reads _italic_ and **bold** between spaces", () => {
    expect(inlineTokens("a _planned with offline rules_ job, **not sent**")).toEqual([
      { kind: "text", text: "a " }, { kind: "italic", text: "planned with offline rules" },
      { kind: "text", text: " job, " }, { kind: "bold", text: "not sent" },
    ]);
  });
});
