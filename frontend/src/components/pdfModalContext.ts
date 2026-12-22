export interface PdfSummaryRequest {
  url: string;
  title: string;
  context?: string;
}

export type SummaryBlock =
  | { kind: "paragraph"; text: string }
  | { kind: "list"; items: string[] };

export function parseSummaryBlocks(text: string): SummaryBlock[] {
  const lines = text
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);
  const blocks: SummaryBlock[] = [];
  let listItems: string[] = [];

  function flushList(): void {
    if (listItems.length > 0) {
      blocks.push({ kind: "list", items: listItems });
      listItems = [];
    }
  }

  for (const line of lines) {
    if (/^[-*•]\s+/.test(line)) {
      listItems.push(line.replace(/^[-*•]\s+/, ""));
    } else {
      flushList();
      blocks.push({ kind: "paragraph", text: line });
    }
  }
  flushList();
  return blocks;
}

export function isOutsideDialogRect(
  clientX: number,
  clientY: number,
  rect: DOMRect,
): boolean {
  return (
    clientX < rect.left ||
    clientX > rect.right ||
    clientY < rect.top ||
    clientY > rect.bottom
  );
}
