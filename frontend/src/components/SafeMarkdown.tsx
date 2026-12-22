import type { ChatCitation } from "../api/chat";
import { safeUrl } from "../lib/format";
import { parseInlineTokens, parseMarkdownBlocks, type InlineToken } from "../lib/markdown";

function CitationPill({
  index,
  citation,
  onCiteClick,
}: {
  index: number;
  citation?: ChatCitation;
  onCiteClick?: (index: number) => void;
}) {
  if (onCiteClick && citation) {
    return (
      <button
        type="button"
        onClick={() => onCiteClick(index)}
        title={citation.title || `Fuente ${index}`}
        className="inline-cite"
      >
        [{index}]
      </button>
    );
  }
  const href = citation?.url ? safeUrl(citation.url) : "#";
  if (href === "#") {
    return <span className="inline-cite">[{index}]</span>;
  }
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      title={citation?.title || `Fuente ${index}`}
      className="inline-cite"
    >
      [{index}]
    </a>
  );
}

function renderInlineToken(
  token: InlineToken,
  key: string,
  citationMap: Map<number, ChatCitation>,
  onCiteClick?: (index: number) => void,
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
      return (
        <CitationPill
          key={key}
          index={token.index}
          citation={citationMap.get(token.index)}
          onCiteClick={onCiteClick}
        />
      );
    case "text":
      return <span key={key}>{token.value}</span>;
  }
}

function InlineText({
  text,
  citationMap,
  onCiteClick,
}: {
  text: string;
  citationMap: Map<number, ChatCitation>;
  onCiteClick?: (index: number) => void;
}) {
  const tokens = parseInlineTokens(text);
  return (
    <>
      {tokens.map((tok, idx) =>
        renderInlineToken(tok, `${tok.kind}-${idx}`, citationMap, onCiteClick),
      )}
    </>
  );
}

export function SafeMarkdown({
  text,
  citations = [],
  onCiteClick,
}: {
  text: string;
  citations?: ChatCitation[];
  onCiteClick?: (index: number) => void;
}) {
  const citationMap = new Map<number, ChatCitation>();
  for (const cit of citations) {
    citationMap.set(cit.index, cit);
  }
  const blocks = parseMarkdownBlocks(text);

  return (
    <>
      {blocks.map((block, idx) => {
        const key = `${block.kind}-${idx}`;
        switch (block.kind) {
          case "hr":
            return <hr key={key} />;
          case "heading": {
            const Tag = block.level === 1 ? "h1" : block.level === 2 ? "h2" : "h3";
            return (
              <Tag key={key}>
                <InlineText text={block.text} citationMap={citationMap} onCiteClick={onCiteClick} />
              </Tag>
            );
          }
          case "ul":
            return (
              <ul key={key}>
                {block.items.map((item, itemIdx) => (
                  <li key={`${key}-${itemIdx}`}>
                    <InlineText text={item} citationMap={citationMap} onCiteClick={onCiteClick} />
                  </li>
                ))}
              </ul>
            );
          case "ol":
            return (
              <ol key={key}>
                {block.items.map((item, itemIdx) => (
                  <li key={`${key}-${itemIdx}`}>
                    <InlineText text={item} citationMap={citationMap} onCiteClick={onCiteClick} />
                  </li>
                ))}
              </ol>
            );
          case "table":
            return (
              <div key={key} className="table-block">
                <div className="table-scroll" tabIndex={0} role="region" aria-label="Tabla de la respuesta">
                  <table>
                    <thead>
                      <tr>
                        {block.headers.map((header, hIdx) => (
                          <th key={`${key}-h-${hIdx}`}>
                            <InlineText
                              text={header}
                              citationMap={citationMap}
                              onCiteClick={onCiteClick}
                            />
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {block.rows.map((row, rIdx) => (
                        <tr key={`${key}-r-${rIdx}`}>
                          {row.map((cell, cIdx) => (
                            <td key={`${key}-c-${rIdx}-${cIdx}`}>
                              <InlineText
                                text={cell}
                                citationMap={citationMap}
                                onCiteClick={onCiteClick}
                              />
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            );
          case "paragraph":
            return (
              <p key={key}>
                <InlineText text={block.text} citationMap={citationMap} onCiteClick={onCiteClick} />
              </p>
            );
        }
      })}
    </>
  );
}
