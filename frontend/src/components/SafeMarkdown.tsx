import type { ChatCitation } from "../api/chat";
import { safeUrl } from "../lib/format";
import { parseInlineTokens, parseMarkdownBlocks, type InlineToken } from "../lib/markdown";
import { DataTableRegion } from "./ui";

function CitationPill({ index, citation }: { index: number; citation?: ChatCitation }) {
  const href = citation?.url ? safeUrl(citation.url) : "#";
  if (href === "#") {
    return (
      <span className="mx-0.5 inline-flex items-center rounded bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-600">
        [{index}]
      </span>
    );
  }
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      title={citation?.title || `Fuente ${index}`}
      className="mx-0.5 inline-flex items-center rounded bg-cyan-50 px-1.5 py-0.5 text-[11px] font-semibold text-cyan-800 hover:bg-cyan-100"
    >
      [{index}]
    </a>
  );
}

function renderInlineToken(
  token: InlineToken,
  key: string,
  citationMap: Map<number, ChatCitation>,
) {
  switch (token.kind) {
    case "strong":
      return <strong key={key}>{token.value}</strong>;
    case "em":
      return <em key={key}>{token.value}</em>;
    case "code":
      return (
        <code key={key} className="rounded bg-slate-100 px-1 py-0.5 font-mono text-xs text-slate-800">
          {token.value}
        </code>
      );
    case "link":
      return (
        <a
          key={key}
          href={token.href}
          target="_blank"
          rel="noopener noreferrer"
          className="text-cyan-800 underline decoration-cyan-300 underline-offset-2 hover:text-cyan-950"
        >
          {token.label}
        </a>
      );
    case "citation":
      return <CitationPill key={key} index={token.index} citation={citationMap.get(token.index)} />;
    case "text":
      return <span key={key}>{token.value}</span>;
  }
}

function InlineText({
  text,
  citationMap,
}: {
  text: string;
  citationMap: Map<number, ChatCitation>;
}) {
  const tokens = parseInlineTokens(text);
  return <>{tokens.map((tok, idx) => renderInlineToken(tok, `${tok.kind}-${idx}`, citationMap))}</>;
}

export function SafeMarkdown({
  text,
  citations = [],
}: {
  text: string;
  citations?: ChatCitation[];
}) {
  const citationMap = new Map<number, ChatCitation>();
  for (const cit of citations) {
    citationMap.set(cit.index, cit);
  }
  const blocks = parseMarkdownBlocks(text);

  return (
    <div className="space-y-3 text-sm leading-6 text-slate-800">
      {blocks.map((block, idx) => {
        const key = `${block.kind}-${idx}`;
        switch (block.kind) {
          case "hr":
            return <hr key={key} className="border-slate-200" />;
          case "heading": {
            const cls =
              block.level === 1
                ? "text-lg font-semibold text-slate-900"
                : block.level === 2
                  ? "text-base font-semibold text-slate-900"
                  : "text-sm font-semibold text-slate-900";
            return (
              <h3 key={key} className={cls}>
                <InlineText text={block.text} citationMap={citationMap} />
              </h3>
            );
          }
          case "ul":
            return (
              <ul key={key} className="list-disc space-y-1 pl-5">
                {block.items.map((item, itemIdx) => (
                  <li key={`${key}-${itemIdx}`}>
                    <InlineText text={item} citationMap={citationMap} />
                  </li>
                ))}
              </ul>
            );
          case "ol":
            return (
              <ol key={key} className="list-decimal space-y-1 pl-5">
                {block.items.map((item, itemIdx) => (
                  <li key={`${key}-${itemIdx}`}>
                    <InlineText text={item} citationMap={citationMap} />
                  </li>
                ))}
              </ol>
            );
          case "table":
            return (
              <DataTableRegion key={key} label="Tabla de la respuesta">
                <table className="w-full min-w-[420px] border-collapse text-left text-xs">
                  <thead className="bg-slate-50 font-semibold text-slate-600 uppercase">
                    <tr>
                      {block.headers.map((header, hIdx) => (
                        <th key={`${key}-h-${hIdx}`} className="px-3 py-2">
                          <InlineText text={header} citationMap={citationMap} />
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {block.rows.map((row, rIdx) => (
                      <tr key={`${key}-r-${rIdx}`} className="border-t border-slate-100">
                        {row.map((cell, cIdx) => (
                          <td key={`${key}-c-${rIdx}-${cIdx}`} className="px-3 py-2">
                            <InlineText text={cell} citationMap={citationMap} />
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </DataTableRegion>
            );
          case "paragraph":
            return (
              <p key={key}>
                <InlineText text={block.text} citationMap={citationMap} />
              </p>
            );
        }
      })}
    </div>
  );
}
