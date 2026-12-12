import { isValidElement, useEffect, useRef, useState } from "react";
import type { FormEvent, KeyboardEvent, ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { useParams, useNavigate } from "react-router-dom";
import ReactMarkdown from "react-markdown";
import { assistantApi, repoApi } from "../api/endpoints";
import type { AssistantAnswer } from "../api/types";
import { Button, Card, ErrorBanner } from "../components/ui";

/* ------------------------------------------------------------------ */
/* Types & helpers                                                     */
/* ------------------------------------------------------------------ */

interface Turn {
  id: number;
  question: string;
  answer?: AssistantAnswer;
  error?: string;
}

const EXAMPLES = [
  "What is this repo about?",
  "Who owns this repository?",
  "When was it created and last updated?",
  "Which technologies and languages does it use?",
  "Which APIs does it expose?",
  "Where is the main entry point?",
];

function formatLatency(ms: number): string {
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)}s` : `${ms} ms`;
}

/** Clipboard copy with a fallback for non-secure (http) contexts. */
async function copyToClipboard(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    /* fall through to the legacy path */
  }
  try {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(ta);
    return ok;
  } catch {
    return false;
  }
}

/** Extract plain text from a React node tree (used for code blocks). */
function nodeToText(node: ReactNode): string {
  if (node == null || typeof node === "boolean") return "";
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(nodeToText).join("");
  if (isValidElement(node)) return nodeToText((node.props as any).children);
  return "";
}

/** Plain-text version of an answer, used by "Copy response". */
function answerToText(answer: AssistantAnswer): string {
  let text = answer.answer.trim();
  if (answer.citations.length) {
    text +=
      "\n\nSources:\n" +
      answer.citations
        .map((c) => `- ${c.file_path}${c.line != null ? `:${c.line}` : ""}`)
        .join("\n");
  }
  return text;
}

/* ------------------------------------------------------------------ */
/* Small icons (inline SVG, no dependency)                             */
/* ------------------------------------------------------------------ */

const iconProps = {
  width: 14,
  height: 14,
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 2,
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
  "aria-hidden": true,
};

const CopyIcon = () => (
  <svg {...iconProps}>
    <rect x="9" y="9" width="13" height="13" rx="2" />
    <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" />
  </svg>
);
const CheckIcon = () => (
  <svg {...iconProps}>
    <polyline points="20 6 9 17 4 12" />
  </svg>
);
const EditIcon = () => (
  <svg {...iconProps}>
    <path d="M12 20h9" />
    <path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z" />
  </svg>
);
const RefreshIcon = () => (
  <svg {...iconProps}>
    <polyline points="23 4 23 10 17 10" />
    <path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10" />
  </svg>
);
const FileIcon = () => (
  <svg {...iconProps} width={12} height={12}>
    <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z" />
    <polyline points="14 2 14 8 20 8" />
  </svg>
);
const SparkIcon = () => (
  <svg {...iconProps} width={16} height={16}>
    <path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9Z" />
    <path d="M19 15l.7 1.8L21.5 17.5l-1.8.7L19 20l-.7-1.8-1.8-.7 1.8-.7Z" />
  </svg>
);
const SendIcon = () => (
  <svg {...iconProps} width={16} height={16}>
    <line x1="22" y1="2" x2="11" y2="13" />
    <polygon points="22 2 15 22 11 13 2 9 22 2" />
  </svg>
);

/* ------------------------------------------------------------------ */
/* Copy button                                                         */
/* ------------------------------------------------------------------ */

function CopyButton({
  text,
  label = "Copy",
  className = "",
}: {
  text: string;
  label?: string;
  className?: string;
}) {
  const [copied, setCopied] = useState(false);
  const timer = useRef<number | undefined>(undefined);

  useEffect(() => () => window.clearTimeout(timer.current), []);

  async function onClick() {
    const ok = await copyToClipboard(text);
    if (!ok) return;
    setCopied(true);
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setCopied(false), 1800);
  }

  return (
    <button
      type="button"
      onClick={onClick}
      title={label}
      className={`inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-xs font-medium transition-colors ${
        copied
          ? "text-emerald-600 dark:text-emerald-400"
          : "text-muted hover:bg-surface hover:text-content"
      } ${className}`}
    >
      {copied ? <CheckIcon /> : <CopyIcon />}
      <span>{copied ? "Copied" : label}</span>
    </button>
  );
}

/* ------------------------------------------------------------------ */
/* Markdown rendering                                                  */
/* ------------------------------------------------------------------ */

/** Fenced code block with language label and its own copy button. */
function CodeBlock({ children }: { children?: ReactNode }) {
  const child: any = Array.isArray(children) ? children[0] : children;
  const className: string = child?.props?.className ?? "";
  const lang = /language-([\w-]+)/.exec(className)?.[1] ?? "text";
  const code = nodeToText(child?.props?.children ?? children).replace(
    /\n$/,
    "",
  );

  return (
    <div className="my-3 overflow-hidden rounded-lg border border-surface-border bg-surface">
      <div className="flex items-center justify-between border-b border-surface-border bg-surface-hover px-3 py-1">
        <span className="font-mono text-[11px] uppercase tracking-wide text-faint">
          {lang}
        </span>
        <CopyButton text={code} label="Copy code" />
      </div>
      <pre className="overflow-x-auto p-3 text-xs leading-relaxed">
        <code className="font-mono text-content">{code}</code>
      </pre>
    </div>
  );
}

const markdownComponents = {
  h1: (props: any) => (
    <h1
      className="mb-3 mt-5 border-b border-surface-border pb-1.5 text-lg font-semibold text-content first:mt-0"
      {...props}
    />
  ),
  h2: (props: any) => (
    <h2
      className="mb-2 mt-5 text-base font-semibold text-content first:mt-0"
      {...props}
    />
  ),
  h3: (props: any) => (
    <h3
      className="mb-1.5 mt-4 text-sm font-semibold text-content first:mt-0"
      {...props}
    />
  ),
  h4: (props: any) => (
    <h4
      className="mb-1 mt-3 text-xs font-semibold uppercase tracking-wide text-muted first:mt-0"
      {...props}
    />
  ),
  p: (props: any) => (
    <p
      className="my-2 text-sm leading-relaxed text-content first:mt-0 last:mb-0"
      {...props}
    />
  ),
  strong: (props: any) => (
    <strong className="font-semibold text-content" {...props} />
  ),
  em: (props: any) => <em className="italic" {...props} />,
  a: (props: any) => (
    <a
      className="text-sky-600 underline underline-offset-2 hover:text-sky-500 dark:text-sky-400"
      target="_blank"
      rel="noreferrer"
      {...props}
    />
  ),
  ul: (props: any) => (
    <ul
      className="my-2 ml-5 list-disc space-y-1.5 text-sm text-content marker:text-sky-500"
      {...props}
    />
  ),
  ol: (props: any) => (
    <ol
      className="my-2 ml-5 list-decimal space-y-1.5 text-sm text-content marker:font-medium marker:text-sky-500"
      {...props}
    />
  ),
  li: (props: any) => (
    <li
      className="pl-1 leading-relaxed [&>ul]:mt-1.5 [&>ol]:mt-1.5"
      {...props}
    />
  ),
  blockquote: (props: any) => (
    <blockquote
      className="my-3 rounded-r-md border-l-4 border-sky-500/60 bg-surface py-1.5 pl-3 pr-2 text-sm text-muted"
      {...props}
    />
  ),
  hr: () => <hr className="my-4 border-surface-border" />,
  table: (props: any) => (
    <div className="my-3 overflow-x-auto rounded-lg border border-surface-border">
      <table className="w-full border-collapse text-left text-xs" {...props} />
    </div>
  ),
  thead: (props: any) => <thead className="bg-surface" {...props} />,
  th: (props: any) => (
    <th
      className="border-b border-surface-border px-3 py-2 font-semibold text-content"
      {...props}
    />
  ),
  td: (props: any) => (
    <td
      className="border-b border-surface-border px-3 py-2 align-top text-content"
      {...props}
    />
  ),
  // Inline code only. Fenced blocks are rendered by `pre` -> CodeBlock below.
  code: ({ className, children }: any) => (
    <code
      className={`rounded bg-surface px-1.5 py-0.5 font-mono text-[0.8rem] text-sky-700 dark:text-sky-300 ${className ?? ""}`}
    >
      {children}
    </code>
  ),
  pre: ({ children }: any) => <CodeBlock>{children}</CodeBlock>,
};

/* ------------------------------------------------------------------ */
/* Message pieces                                                      */
/* ------------------------------------------------------------------ */

function Citations({ answer }: { answer: AssistantAnswer }) {
  const { repoId } = useParams();
  const navigate = useNavigate();
  if (!answer.citations.length) return null;
  return (
    <div className="mt-4 border-t border-surface-border pt-3">
      <p className="mb-2 text-xs font-medium uppercase tracking-wide text-muted">
        Sources
      </p>
      <ul className="flex flex-wrap gap-1.5">
        {answer.citations.map((c, i) => (
          <li key={i}>
            <button
              type="button"
              title={`Open ${c.file_path}${c.line != null ? ` (line ${c.line})` : ""}`}
              onClick={() =>
                navigate(
                  `/repos/${repoId}/files?file=${encodeURIComponent(c.file_path)}`,
                )
              }
              className="inline-flex max-w-full items-center gap-1.5 rounded-md border border-surface-border bg-surface px-2 py-1 font-mono text-[11px] text-sky-700 transition-colors hover:border-sky-400 hover:text-sky-600 dark:text-sky-300"
            >
              <FileIcon />
              <span className="truncate">
                {c.file_path}
                {c.line != null ? `:${c.line}` : ""}
              </span>
            </button>
          </li>
        ))}
      </ul>
      {answer.dropped_citations.length > 0 && (
        <p className="mt-2 text-xs text-amber-500">
          {answer.dropped_citations.length} reference(s) could not be verified
          against the index and were removed.
        </p>
      )}
    </div>
  );
}

function Avatar() {
  return (
    <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-sky-500/10 text-sky-600 ring-1 ring-sky-500/20 dark:text-sky-400">
      <SparkIcon />
    </div>
  );
}

function UserMessage({
  turn,
  canEdit,
  onEdit,
}: {
  turn: Turn;
  canEdit: boolean;
  onEdit: () => void;
}) {
  return (
    <div className="group flex items-start justify-end gap-2">
      <div className="mt-1 flex shrink-0 items-center opacity-0 transition-opacity group-hover:opacity-100 focus-within:opacity-100">
        <CopyButton text={turn.question} label="Copy" />
        {canEdit && (
          <button
            type="button"
            onClick={onEdit}
            title="Edit and re-ask this question"
            className="inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-xs font-medium text-muted transition-colors hover:bg-surface hover:text-content"
          >
            <EditIcon />
            <span>Edit</span>
          </button>
        )}
      </div>
      <div className="max-w-[80%] whitespace-pre-wrap break-words rounded-2xl rounded-tr-sm bg-sky-600 px-4 py-2.5 text-sm leading-relaxed text-white shadow-sm">
        {turn.question}
      </div>
    </div>
  );
}

function TypingBubble() {
  return (
    <div className="flex items-start gap-3">
      <Avatar />
      <div className="flex items-center gap-3 rounded-2xl rounded-tl-sm border border-surface-border bg-surface-hover px-4 py-3 shadow-sm">
        <span className="flex gap-1" aria-hidden>
          {[0, 150, 300].map((d) => (
            <span
              key={d}
              className="h-1.5 w-1.5 animate-bounce rounded-full bg-sky-500"
              style={{ animationDelay: `${d}ms` }}
            />
          ))}
        </span>
        <span className="text-sm text-muted">
          Retrieving context and generating answer...
        </span>
      </div>
    </div>
  );
}

function AssistantMessage({
  turn,
  isLast,
  busy,
  onRegenerate,
}: {
  turn: Turn;
  isLast: boolean;
  busy: boolean;
  onRegenerate: () => void;
}) {
  const { answer, error } = turn;
  if (!answer && !error) return null;

  return (
    <div className="flex items-start gap-3">
      <Avatar />
      <div className="min-w-0 max-w-[calc(100%-2.75rem)]">
        {error && <ErrorBanner message={error} />}
        {answer && (
          <div className="select-text rounded-2xl rounded-tl-sm border border-surface-border bg-surface-hover px-4 pb-2 pt-3 shadow-sm">
            <div className="break-words">
              <ReactMarkdown components={markdownComponents}>
                {answer.answer}
              </ReactMarkdown>
            </div>

            <Citations answer={answer} />

            {answer.uncertainty_note && (
              <p className="mt-3 rounded-md bg-amber-500/10 px-3 py-2 text-xs text-amber-600 dark:text-amber-400">
                {answer.uncertainty_note}
              </p>
            )}

            {/* footer: actions + meta, still inside the single response box */}
            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-surface-border pt-2">
              <div className="-ml-2 flex items-center gap-1">
                <CopyButton text={answerToText(answer)} label="Copy response" />
                {isLast && (
                  <button
                    type="button"
                    onClick={onRegenerate}
                    disabled={busy}
                    className="inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-xs font-medium text-muted transition-colors hover:bg-surface hover:text-content disabled:opacity-50"
                  >
                    <RefreshIcon />
                    <span>Regenerate</span>
                  </button>
                )}
              </div>
              <p className="text-xs text-faint">
                {answer.provider} / {answer.model} &middot;{" "}
                {formatLatency(answer.latency_ms)}
              </p>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function Notice({ children }: { children: ReactNode }) {
  return (
    <div className="shrink-0 rounded-md border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-800 dark:border-amber-800/50 dark:bg-amber-950/40 dark:text-amber-300">
      {children}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Main view                                                           */
/* ------------------------------------------------------------------ */

export function AssistantView() {
  const { repoId = "" } = useParams();
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [editingIndex, setEditingIndex] = useState<number | null>(null);

  const scrollRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const idRef = useRef(0);
  const editBackup = useRef<Turn[] | null>(null);

  const providers = useQuery({
    queryKey: ["assistant-providers"],
    queryFn: assistantApi.providerStatus,
  });
  const repo = useQuery({
    queryKey: ["repo", repoId],
    queryFn: () => repoApi.get(repoId),
  });

  const providerList = providers.data
    ? (
        Object.entries(providers.data) as [
          string,
          { configured: boolean; cloud: boolean; healthy?: boolean },
        ][]
      ).filter(([key]) => !key.startsWith("_"))
    : [];
  const anyConfigured = providerList.some(([, p]) => p.configured);
  const cloudOnlyConfigured =
    anyConfigured && providerList.every(([, p]) => !p.configured || p.cloud);
  const cloudGloballyOff = providers.data?._cloud_enabled === false;
  const cloudRepoOff = repo.data ? !repo.data.cloud_ai_allowed : false;

  // keep the newest message in view
  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
  }, [turns, busy]);

  // auto-grow the textarea (max ~6 lines)
  useEffect(() => {
    const el = inputRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }, [question]);

  async function send(raw: string) {
    const q = raw.trim();
    if (!q || busy) return;
    const id = ++idRef.current;
    // multi-turn: send the last answered turns as conversation context
    const history = turns
      .filter((t) => t.answer?.answer)
      .slice(-3)
      .flatMap((t) => [
        { role: "user" as const, content: t.question },
        { role: "assistant" as const, content: t.answer!.answer.slice(0, 1500) },
      ]);
    setQuestion("");
    setEditingIndex(null);
    editBackup.current = null;
    setTurns((t) => [...t, { id, question: q }]);
    setBusy(true);
    try {
      const answer = await assistantApi.ask(repoId, q, undefined, history);
      setTurns((t) => t.map((x) => (x.id === id ? { ...x, answer } : x)));
    } catch (err) {
      const message = err instanceof Error ? err.message : "Request failed";
      setTurns((t) =>
        t.map((x) => (x.id === id ? { ...x, error: message } : x)),
      );
    } finally {
      setBusy(false);
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    void send(question);
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    // Enter sends, Shift+Enter inserts a new line (ignore IME composition)
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      void send(question);
    }
  }

  function startEdit(index: number) {
    if (busy) return;
    editBackup.current = turns;
    setEditingIndex(index);
    setQuestion(turns[index].question);
    // drop this turn and everything after it; the edited question is re-asked from the input
    setTurns((t) => t.slice(0, index));
    requestAnimationFrame(() => inputRef.current?.focus());
  }

  function cancelEdit() {
    if (editBackup.current) setTurns(editBackup.current);
    editBackup.current = null;
    setEditingIndex(null);
    setQuestion("");
  }

  function regenerate(index: number) {
    if (busy) return;
    const q = turns[index].question;
    setTurns((t) => t.slice(0, index));
    void send(q);
  }

  return (
    <div className="flex h-[calc(100vh-19rem)] min-h-[28rem] flex-col gap-3">
      {providers.isSuccess && !anyConfigured && (
        <Notice>
          No AI providers are configured. Install and start Ollama locally, or
          set an API key (e.g. GROQ_API_KEY in backend/.env with
          CLOUD_AI_ENABLED=true). Static code intelligence features remain fully
          available.
        </Notice>
      )}
      {providers.isSuccess && cloudOnlyConfigured && cloudGloballyOff && (
        <Notice>
          Only cloud AI providers are configured, but CLOUD_AI_ENABLED=false in
          backend/.env. Set it to true and restart the backend to enable cloud
          answers.
        </Notice>
      )}
      {providers.isSuccess &&
        cloudOnlyConfigured &&
        !cloudGloballyOff &&
        cloudRepoOff && (
          <Notice>
            Only cloud AI providers are configured, but Cloud AI is OFF for this
            repository. Click the &quot;Cloud AI OFF&quot; button in the header
            to allow cloud answers for it.
          </Notice>
        )}

      <Card className="flex min-h-0 flex-1 flex-col overflow-hidden p-0">
        {/* ---------- conversation ---------- */}
        <div
          ref={scrollRef}
          className="flex-1 overflow-y-auto px-4 py-5 sm:px-6"
        >
          {turns.length === 0 ? (
            <div className="flex h-full flex-col items-center justify-center gap-5 text-center">
              <div className="flex h-12 w-12 items-center justify-center rounded-full bg-sky-500/10 text-sky-600 ring-1 ring-sky-500/20 dark:text-sky-400">
                <SparkIcon />
              </div>
              <div>
                <h2 className="text-base font-semibold text-content">
                  Ask about this repository
                </h2>
                <p className="mt-1 text-sm text-muted">
                  Answers are grounded in the indexed source code, with file
                  references.
                </p>
              </div>
              <div className="flex max-w-lg flex-wrap justify-center gap-2">
                {EXAMPLES.map((ex) => (
                  <button
                    key={ex}
                    type="button"
                    disabled={busy}
                    onClick={() => void send(ex)}
                    className="rounded-full border border-surface-border bg-surface px-3 py-1.5 text-xs text-muted transition-colors hover:bg-surface-hover hover:text-content disabled:opacity-50"
                  >
                    {ex}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="mx-auto flex max-w-4xl flex-col gap-6">
              {turns.map((turn, i) => {
                const isLast = i === turns.length - 1;
                return (
                  <div key={turn.id} className="flex flex-col gap-3">
                    <UserMessage
                      turn={turn}
                      canEdit={!busy}
                      onEdit={() => startEdit(i)}
                    />
                    {!turn.answer && !turn.error && busy && isLast ? (
                      <TypingBubble />
                    ) : (
                      <AssistantMessage
                        turn={turn}
                        isLast={isLast}
                        busy={busy}
                        onRegenerate={() => regenerate(i)}
                      />
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* ---------- composer ---------- */}
        <div className="border-t border-surface-border bg-surface px-4 py-3 sm:px-6">
          <div className="mx-auto max-w-4xl">
            {editingIndex != null && (
              <div className="mb-2 flex items-center justify-between rounded-md bg-amber-500/10 px-3 py-1.5 text-xs text-amber-600 dark:text-amber-400">
                <span>Editing your question. Press Send to re-ask it.</span>
                <button
                  type="button"
                  onClick={cancelEdit}
                  className="font-medium underline"
                >
                  Cancel
                </button>
              </div>
            )}
            <form
              onSubmit={onSubmit}
              className="flex items-end gap-2 rounded-2xl border border-surface-border bg-surface-hover p-2 focus-within:border-sky-500/60 focus-within:ring-2 focus-within:ring-sky-500/20"
            >
              <textarea
                ref={inputRef}
                rows={1}
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                onKeyDown={onKeyDown}
                placeholder="Ask about this repository..."
                className="max-h-40 min-h-[2.25rem] flex-1 resize-none bg-transparent px-2 py-1.5 text-sm text-content placeholder:text-faint focus:outline-none"
              />
              <Button type="submit" disabled={busy || !question.trim()}>
                <span className="inline-flex items-center gap-1.5">
                  <SendIcon />
                  {editingIndex != null ? "Re-ask" : "Send"}
                </span>
              </Button>
            </form>
            <p className="mt-1.5 flex items-center justify-between px-1 text-[11px] text-faint">
              <span>Enter to send &middot; Shift+Enter for a new line</span>
              {turns.length > 0 && !busy && (
                <button
                  type="button"
                  onClick={() => {
                    setTurns([]);
                    setEditingIndex(null);
                  }}
                  className="font-medium text-faint transition-colors hover:text-content"
                >
                  Clear chat
                </button>
              )}
            </p>
          </div>
        </div>
      </Card>
    </div>
  );
}
