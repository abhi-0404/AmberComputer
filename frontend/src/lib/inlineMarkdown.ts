/** Inline Markdown for Amber's reports: **bold** and _italic_, everything else plain text.
 *  As in CommonMark, an underscore INSIDE a word is just a character: "Spec_26-23-00_LV_Switchgear.pdf"
 *  stays a file name (the F-02 browser test caught the old rule turning part of it into italics). */
export type InlineToken = { kind: "text" | "bold" | "italic"; text: string };

// _italic_ only when the underscores do NOT touch a letter or digit on the outside
const PATTERN = /(\*\*[^*]+\*\*|(?<![A-Za-z0-9])_[^_\n]+_(?![A-Za-z0-9]))/g;

export function inlineTokens(text: string): InlineToken[] {
  return text.split(PATTERN).filter((p) => p !== "").map((part) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) return { kind: "bold", text: part.slice(2, -2) };
    if (part.startsWith("_") && part.endsWith("_") && part.length > 2) return { kind: "italic", text: part.slice(1, -1) };
    return { kind: "text", text: part };
  });
}
