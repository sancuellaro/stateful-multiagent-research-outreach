/** Safe text highlight — splits snippet string, no HTML injection. */

export function HighlightSnippet({ text, query }: { text: string; query: string }) {
  const terms = query
    .split(/\s+/)
    .map((t) => t.trim())
    .filter((t) => t.length > 1);
  if (terms.length === 0) {
    return <span>{text}</span>;
  }
  const pattern = new RegExp(`(${terms.map(escapeRegExp).join("|")})`, "gi");
  const parts = text.split(pattern);
  const highlight = new Set(terms.map((t) => t.toLowerCase()));
  return (
    <span>
      {parts.map((part, index) =>
        highlight.has(part.toLowerCase()) ? (
          <mark key={index} className="rounded bg-yellow-200 px-0.5">
            {part}
          </mark>
        ) : (
          <span key={index}>{part}</span>
        ),
      )}
    </span>
  );
}

function escapeRegExp(value: string) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}