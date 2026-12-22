import type { ChatCitation } from "../api/chat";
import { safeUrl } from "../lib/format";
import { parseInlineTokens, parseMarkdownBlocks, type InlineToken } from "../lib/markdown";
import { DataTableRegion } from "./ui";

function CitationPill({ index, citation }: { index: number; citation?: ChatCitation }) {
  const href = citation?.url ? safeUrl(citation.url) : "#";
  if (href === "#") {
    return <span className="uc-md-cit uc-md-cit-plain">[{index}]</span>;
  }
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      title={citation?.title || `Fuente ${index}`}
      className="uc-md-cit"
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
      return <code key={key}>{token.value}</code>;
    case "link":
      return (
        <a key={key} href={token.href} target="_blank" rel="noopener noreferrer">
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
    <div className="uc-md">
      {blocks.map((block, idx) => {
        const key = `${block.kind}-${idx}`;
        switch (block.kind) {
          case "hr":
            return <hr key={key} style={{ border: 0, borderTop: "1px solid var(--border)" }} />;
          case "heading":
            return (
              <h3 key={key} style={{ fontSize: block.level === 1 ? 18 : block.level === 2 ? 16 : 14.5 }}>
                <InlineText text={block.text} citationMap={citationMap} />
              </h3>
            );
          case "ul":
            return (
              <ul key={key}>
                {block.items.map((item, itemIdx) => (
                  <li key={`${key}-${itemIdx}`}>
                    <InlineText text={item} citationMap={citationMap} />
                  </li>
                ))}
              </ul>
            );
          case "ol":
            return (
              <ol key={key}>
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
                <table className="hub-table">
                  <thead>
                    <tr>
                      {block.headers.map((header, hIdx) => (
                        <th key={`${key}-h-${hIdx}`}>
                          <InlineText text={header} citationMap={citationMap} />
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {block.rows.map((row, rIdx) => (
                      <tr key={`${key}-r-${rIdx}`}>
                        {row.map((cell, cIdx) => (
                          <td key={`${key}-c-${rIdx}-${cIdx}`}>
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
