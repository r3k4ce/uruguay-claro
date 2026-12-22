import { safeUrl } from "./format";

export type InlineToken =
  | { kind: "text"; value: string }
  | { kind: "strong"; value: string }
  | { kind: "em"; value: string }
  | { kind: "code"; value: string }
  | { kind: "link"; label: string; href: string }
  | { kind: "citation"; index: number };

export type MarkdownBlock =
  | { kind: "heading"; level: 1 | 2 | 3; text: string }
  | { kind: "paragraph"; text: string }
  | { kind: "ul"; items: string[] }
  | { kind: "ol"; items: string[] }
  | { kind: "table"; headers: string[]; rows: string[][] }
  | { kind: "hr" };

const INLINE_PATTERN =
  /\*\*([^*]+)\*\*|`([^`]+)`|\[([^\]]+)\]\(([^)\s]+)\)|\[(\d+)\]|(?<!\*)\*([^*\n]+)\*(?!\*)/g;

const HEADING_RE = /^(#{1,3})\s+(.+)$/;
const UL_RE = /^\s*[-*•]\s+(.+)$/;
const OL_RE = /^\s*\d+\.\s+(.+)$/;
const HR_RE = /^\s*(?:---|\*\*\*)\s*$/;
const TABLE_SEP_RE = /^\s*\|?[\s:-]+\|[\s|:-]+\|?\s*$/;

function buildInlineToken(match: RegExpExecArray): InlineToken {
  if (match[1] !== undefined) {
    return { kind: "strong", value: match[1] };
  }
  if (match[2] !== undefined) {
    return { kind: "code", value: match[2] };
  }
  if (match[3] !== undefined && match[4] !== undefined) {
    return { kind: "link", label: match[3], href: safeUrl(match[4]) };
  }
  if (match[5] !== undefined) {
    return { kind: "citation", index: Number(match[5]) };
  }
  return { kind: "em", value: match[6] ?? "" };
}

export function parseInlineTokens(text: string): InlineToken[] {
  const tokens: InlineToken[] = [];
  let cursor = 0;
  INLINE_PATTERN.lastIndex = 0;
  let match = INLINE_PATTERN.exec(text);
  while (match !== null) {
    if (match.index > cursor) {
      tokens.push({ kind: "text", value: text.slice(cursor, match.index) });
    }
    tokens.push(buildInlineToken(match));
    cursor = match.index + match[0].length;
    match = INLINE_PATTERN.exec(text);
  }
  if (cursor < text.length) {
    tokens.push({ kind: "text", value: text.slice(cursor) });
  }
  return tokens;
}

function splitTableCells(line: string): string[] {
  return line
    .trim()
    .replace(/^\|/, "")
    .replace(/\|$/, "")
    .split("|")
    .map((cell) => cell.trim());
}

function tryConsumeTable(
  lines: string[],
  start: number,
): { block: MarkdownBlock; nextIndex: number } | null {
  const headerLine = lines[start] ?? "";
  const sepLine = lines[start + 1] ?? "";
  if (!headerLine.includes("|") || !TABLE_SEP_RE.test(sepLine)) {
    return null;
  }
  const headers = splitTableCells(headerLine);
  const rows: string[][] = [];
  let idx = start + 2;
  while (idx < lines.length && (lines[idx] ?? "").includes("|")) {
    const trimmed = (lines[idx] ?? "").trim();
    if (!trimmed) {
      break;
    }
    rows.push(splitTableCells(trimmed));
    idx += 1;
  }
  return { block: { kind: "table", headers, rows }, nextIndex: idx };
}

function consumeList(
  lines: string[],
  start: number,
  pattern: RegExp,
  kind: "ul" | "ol",
): { block: MarkdownBlock; nextIndex: number } {
  const items: string[] = [];
  let idx = start;
  while (idx < lines.length) {
    const match = pattern.exec(lines[idx] ?? "");
    if (!match?.[1]) {
      break;
    }
    items.push(match[1].trim());
    idx += 1;
  }
  return { block: { kind, items }, nextIndex: idx };
}

function tryConsumeHeadingOrHr(
  line: string,
  idx: number,
): { block: MarkdownBlock; nextIndex: number } | null {
  const trimmed = line.trim();
  if (HR_RE.test(trimmed)) {
    return { block: { kind: "hr" }, nextIndex: idx + 1 };
  }
  const heading = HEADING_RE.exec(trimmed);
  if (heading?.[1] && heading[2]) {
    const level = heading[1].length as 1 | 2 | 3;
    return { block: { kind: "heading", level, text: heading[2].trim() }, nextIndex: idx + 1 };
  }
  return null;
}

function parseSingleBlock(
  lines: string[],
  idx: number,
): { block: MarkdownBlock; nextIndex: number } {
  const line = lines[idx] ?? "";
  const special = tryConsumeHeadingOrHr(line, idx);
  if (special) {
    return special;
  }
  const table = tryConsumeTable(lines, idx);
  if (table) {
    return table;
  }
  if (UL_RE.test(line)) {
    return consumeList(lines, idx, UL_RE, "ul");
  }
  if (OL_RE.test(line)) {
    return consumeList(lines, idx, OL_RE, "ol");
  }
  return { block: { kind: "paragraph", text: line.trim() }, nextIndex: idx + 1 };
}

export function parseMarkdownBlocks(raw: string): MarkdownBlock[] {
  const lines = (raw || "").replace(/\r\n/g, "\n").split("\n");
  const blocks: MarkdownBlock[] = [];
  let idx = 0;
  while (idx < lines.length) {
    if (!(lines[idx] ?? "").trim()) {
      idx += 1;
      continue;
    }
    const parsed = parseSingleBlock(lines, idx);
    blocks.push(parsed.block);
    idx = parsed.nextIndex;
  }
  return blocks;
}
