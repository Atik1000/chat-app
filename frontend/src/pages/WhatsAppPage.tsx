import { useEffect, useRef, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  ArrowLeft,
  Bot,
  BotOff,
  CheckCircle2,
  MessageCircle,
  Phone,
  RefreshCw,
  Search,
  Send,
  Trash2,
  UserRound,
  AlertCircle,
} from "lucide-react";
import { apiRequest } from "../api/client";
import { ConfirmDialog } from "../components/ConfirmDialog";
import type {
  PaginatedResponse,
  WhatsAppConfig,
  WhatsAppContact,
  WhatsAppMessage,
} from "../types";

function formatShortTime(iso: string | null): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  const now = new Date();
  const sameDay = date.toDateString() === now.toDateString();
  return sameDay
    ? date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
    : date.toLocaleDateString([], { month: "short", day: "numeric" });
}

function formatMessageTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function WhatsAppPage() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [selectedNumber, setSelectedNumber] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [sendError, setSendError] = useState("");
  const [clearConfirmOpen, setClearConfirmOpen] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  const { data: config } = useQuery({
    queryKey: ["whatsapp-config"],
    queryFn: () => apiRequest<WhatsAppConfig>("/api/v1/whatsapp/config/"),
  });

  const contactsParams = new URLSearchParams({ page_size: "100" });
  if (search.trim()) contactsParams.set("search", search.trim());

  const {
    data: contactsData,
    isLoading: loadingContacts,
    refetch: refetchContacts,
    isFetching: fetchingContacts,
  } = useQuery({
    queryKey: ["whatsapp-contacts", search],
    queryFn: () =>
      apiRequest<PaginatedResponse<WhatsAppContact>>(
        `/api/v1/whatsapp/contacts/?${contactsParams.toString()}`
      ),
    refetchInterval: 15_000,
  });

  const contacts = contactsData?.results ?? [];
  const selectedContact = contacts.find((c) => c.wp_number === selectedNumber) ?? null;

  const {
    data: messages = [],
    isLoading: loadingMessages,
    refetch: refetchMessages,
    isFetching: fetchingMessages,
  } = useQuery({
    queryKey: ["whatsapp-messages", selectedNumber],
    queryFn: () =>
      apiRequest<WhatsAppMessage[]>(
        `/api/v1/whatsapp/contacts/${encodeURIComponent(selectedNumber!)}/messages/`
      ),
    enabled: Boolean(selectedNumber),
    refetchInterval: selectedNumber ? 10_000 : false,
  });

  useEffect(() => {
    if (!selectedNumber) return;
    queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
  }, [selectedNumber, messages.length, queryClient]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, selectedNumber]);

  const toggleBotMutation = useMutation({
    mutationFn: ({ wpNumber, action }: { wpNumber: string; action: "on" | "off" }) =>
      apiRequest<{ wp_number: string; auto_bot_reply: boolean }>(
        `/api/v1/whatsapp/contacts/${encodeURIComponent(wpNumber)}/auto-bot/`,
        {
          method: "POST",
          body: JSON.stringify({ action }),
        }
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["whatsapp-contacts"] });
    },
    onError: (err) => {
      setSendError(err instanceof Error ? err.message : "Could not update auto-bot setting.");
    },
  });

  const sendMutation = useMutation({
    mutationFn: ({ wpNumber, message }: { wpNumber: string; message: string }) =>
      apiRequest<{ success: boolean; message: string }>("/api/v1/whatsapp/send/", {
        method: "POST",
        body: JSON.stringify({
          wp_number: wpNumber,
          message_type: "text",
          message,
        }),
      }),
    onSuccess: () => {
      setDraft("");
      setSendError("");
      queryClient.invalidateQueries({ queryKey: ["whatsapp-messages", selectedNumber] });
      queryClient.invalidateQueries({ queryKey: ["whatsapp-contacts"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
    },
    onError: (err) => {
      setSendError(err instanceof Error ? err.message : "Failed to send WhatsApp message.");
    },
  });

  const clearHistoryMutation = useMutation({
    mutationFn: (wpNumber: string) =>
      apiRequest(`/api/v1/whatsapp/contacts/${encodeURIComponent(wpNumber)}/messages/`, {
        method: "DELETE",
      }),
    onSuccess: () => {
      setClearConfirmOpen(false);
      queryClient.invalidateQueries({ queryKey: ["whatsapp-messages", selectedNumber] });
      queryClient.invalidateQueries({ queryKey: ["whatsapp-contacts"] });
    },
    onError: (err) => {
      setClearConfirmOpen(false);
      setSendError(err instanceof Error ? err.message : "Could not clear chat history.");
    },
  });

  const handleSend = (e: FormEvent) => {
    e.preventDefault();
    const text = draft.trim();
    if (!text || !selectedNumber) return;
    setSendError("");
    sendMutation.mutate({ wpNumber: selectedNumber, message: text });
  };

  const handleRefreshAll = () => {
    refetchContacts();
    if (selectedNumber) refetchMessages();
  };

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl sm:text-4xl font-medium text-[var(--color-ink)]">
            WhatsApp inbox
          </h1>
          <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
            View guest conversations, AI concierge replies, and send staff follow-ups.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {config && (
            <div className="inline-flex items-center gap-2 rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-xs text-[var(--color-ink)]">
              <Phone className="h-3.5 w-3.5 text-[var(--color-brand)]" />
              <span className="font-medium tabular-nums">{config.business_number}</span>
              <span className="h-3 w-px bg-[var(--color-border)]" />
              {config.credentials_configured ? (
                <span className="inline-flex items-center gap-1 font-medium text-[var(--color-brand)]">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  Cloud API ready
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 font-medium text-[var(--color-danger)]">
                  <AlertCircle className="h-3.5 w-3.5" />
                  API token missing
                </span>
              )}
            </div>
          )}
          <button
            type="button"
            onClick={handleRefreshAll}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-xs font-medium text-[var(--color-ink)] hover:bg-[var(--color-surface-muted)]"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${fetchingContacts || fetchingMessages ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>
      </div>

      {/* Split-pane Inbox */}
      <div className="grid h-[calc(100vh-14.5rem)] min-h-[520px] grid-cols-1 overflow-hidden rounded-xl border border-[var(--color-border)] bg-white md:grid-cols-[320px_1fr]">
        {/* Contact List */}
        <aside
          className={`flex flex-col border-r border-[var(--color-border)] ${
            selectedNumber ? "hidden md:flex" : "flex"
          }`}
        >
          <div className="border-b border-[var(--color-border)] p-3">
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--color-ink-muted)]" />
              <input
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search guest or number..."
                className="w-full rounded-lg border border-[var(--color-border)] bg-[var(--color-canvas)] py-2 pl-9 pr-3 text-sm focus:border-[var(--color-brand)] focus:bg-white focus:outline-none"
              />
            </div>
          </div>

          <div className="flex-1 divide-y divide-[var(--color-border)] overflow-y-auto">
            {loadingContacts ? (
              <div className="p-6 text-center text-sm text-[var(--color-ink-muted)]">
                Loading conversations...
              </div>
            ) : contacts.length === 0 ? (
              <div className="flex flex-col items-center justify-center p-8 text-center">
                <div className="flex h-11 w-11 items-center justify-center rounded-full bg-[var(--color-brand-soft)] text-[var(--color-brand)]">
                  <MessageCircle className="h-5 w-5" />
                </div>
                <p className="mt-3 text-sm font-medium text-[var(--color-ink)]">No chats yet</p>
                <p className="mt-1 text-xs leading-relaxed text-[var(--color-ink-muted)]">
                  Guest messages sent to{" "}
                  <span className="font-medium tabular-nums">
                    {config?.business_number ?? "+256 200 904000"}
                  </span>{" "}
                  will appear here automatically.
                </p>
              </div>
            ) : (
              contacts.map((contact) => {
                const isActive = contact.wp_number === selectedNumber;
                const displayName = contact.wp_name || contact.wp_number;
                return (
                  <button
                    key={contact.id}
                    type="button"
                    onClick={() => {
                      setSelectedNumber(contact.wp_number);
                      setSendError("");
                    }}
                    className={`flex w-full items-start gap-3 px-4 py-3.5 text-left transition ${
                      isActive ? "bg-[var(--color-brand-soft)]/70" : "hover:bg-[var(--color-canvas)]"
                    }`}
                  >
                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[var(--color-surface-muted)] text-sm font-medium text-[var(--color-ink)]">
                      {displayName.slice(0, 1).toUpperCase()}
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate text-sm font-medium text-[var(--color-ink)]">
                          {displayName}
                        </span>
                        <span className="shrink-0 text-[11px] tabular-nums text-[var(--color-ink-muted)]">
                          {formatShortTime(contact.last_message_at ?? contact.last_user_message_datetime)}
                        </span>
                      </div>
                      <div className="mt-0.5 truncate text-xs text-[var(--color-ink-muted)]">
                        {contact.last_message_preview
                          ? `${contact.last_message_role === "bot" ? "Bot: " : contact.last_message_role === "admin" ? "You: " : ""}${contact.last_message_preview}`
                          : contact.wp_number}
                      </div>
                      <div className="mt-1.5 flex items-center gap-2">
                        <span
                          className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-medium ${
                            contact.auto_bot_reply
                              ? "bg-[var(--color-brand-soft)] text-[var(--color-brand)]"
                              : "bg-[var(--color-surface-muted)] text-[var(--color-ink-muted)]"
                          }`}
                        >
                          {contact.auto_bot_reply ? (
                            <>
                              <Bot className="h-3 w-3" /> Auto-bot
                            </>
                          ) : (
                            <>
                              <BotOff className="h-3 w-3" /> Manual
                            </>
                          )}
                        </span>
                        {contact.unread_message_count > 0 && (
                          <span className="inline-flex h-4 min-w-[16px] items-center justify-center rounded-full bg-[var(--color-brand)] px-1 text-[10px] font-semibold text-white">
                            {contact.unread_message_count}
                          </span>
                        )}
                      </div>
                    </div>
                  </button>
                );
              })
            )}
          </div>
        </aside>

        {/* Thread View */}
        <section className={`flex min-h-0 flex-col ${selectedNumber ? "flex" : "hidden md:flex"}`}>
          {!selectedNumber ? (
            <div className="flex flex-1 flex-col items-center justify-center p-8 text-center">
              <div className="flex h-12 w-12 items-center justify-center rounded-full bg-[var(--color-brand-soft)] text-[var(--color-brand)]">
                <MessageCircle className="h-6 w-6" />
              </div>
              <h2 className="mt-4 font-display text-xl font-medium text-[var(--color-ink)]">
                Select a conversation
              </h2>
              <p className="mt-1 max-w-sm text-sm text-[var(--color-ink-muted)]">
                Choose a WhatsApp contact on the left to inspect full message history, toggle the AI
                concierge, or reply manually.
              </p>
              {config && (
                <div className="mt-6 rounded-lg border border-[var(--color-border)] bg-[var(--color-canvas)] px-4 py-3 text-left text-xs text-[var(--color-ink-muted)] space-y-1">
                  <div>
                    <span className="font-medium text-[var(--color-ink)]">Webhook URL:</span>{" "}
                    <code className="break-all">{config.webhook_url}</code>
                  </div>
                  <div>
                    <span className="font-medium text-[var(--color-ink)]">DeepSeek AI:</span>{" "}
                    {config.deepseek_configured ? "Configured" : "Not configured"} ·{" "}
                    <span className="font-medium text-[var(--color-ink)]">Graph API:</span>{" "}
                    {config.graph_version}
                  </div>
                </div>
              )}
            </div>
          ) : (
            <>
              {/* Thread Header */}
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--color-border)] px-4 py-3">
                <div className="flex items-center gap-3 min-w-0">
                  <button
                    type="button"
                    onClick={() => setSelectedNumber(null)}
                    aria-label="Back to conversations"
                    className="rounded-lg p-1.5 text-[var(--color-ink-muted)] hover:bg-[var(--color-surface-muted)] md:hidden"
                  >
                    <ArrowLeft className="h-4 w-4" />
                  </button>
                  <div className="min-w-0">
                    <div className="truncate text-sm font-semibold text-[var(--color-ink)]">
                      {selectedContact?.wp_name || selectedNumber}
                    </div>
                    <div className="truncate text-xs tabular-nums text-[var(--color-ink-muted)]">
                      {selectedNumber}
                    </div>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <Link
                    to="/bookings?new=1"
                    className="rounded-lg border border-[var(--color-border)] px-3 py-1.5 text-xs font-medium text-[var(--color-ink)] hover:bg-[var(--color-surface-muted)]"
                  >
                    New booking
                  </Link>
                  {selectedContact && (
                    <button
                      type="button"
                      disabled={toggleBotMutation.isPending}
                      onClick={() =>
                        toggleBotMutation.mutate({
                          wpNumber: selectedContact.wp_number,
                          action: selectedContact.auto_bot_reply ? "off" : "on",
                        })
                      }
                      className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                        selectedContact.auto_bot_reply
                          ? "bg-[var(--color-brand-soft)] text-[var(--color-brand)] hover:opacity-90"
                          : "border border-[var(--color-border)] bg-white text-[var(--color-ink)] hover:bg-[var(--color-surface-muted)]"
                      }`}
                    >
                      {selectedContact.auto_bot_reply ? (
                        <>
                          <Bot className="h-3.5 w-3.5" /> Auto-bot ON
                        </>
                      ) : (
                        <>
                          <BotOff className="h-3.5 w-3.5" /> Auto-bot OFF
                        </>
                      )}
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => setClearConfirmOpen(true)}
                    className="inline-flex items-center gap-1 rounded-lg border border-[var(--color-border)] px-2.5 py-1.5 text-xs font-medium text-[var(--color-danger)] hover:bg-[var(--color-danger-soft)]"
                    title="Clear chat history"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    Clear
                  </button>
                </div>
              </div>

              {/* Message List */}
              <div className="flex-1 space-y-3 overflow-y-auto bg-[var(--color-canvas)]/60 p-4">
                {loadingMessages ? (
                  <div className="py-10 text-center text-sm text-[var(--color-ink-muted)]">
                    Loading messages...
                  </div>
                ) : messages.length === 0 ? (
                  <div className="py-10 text-center text-sm text-[var(--color-ink-muted)]">
                    No messages in this conversation yet.
                  </div>
                ) : (
                  messages.map((msg) => {
                    const isUser = msg.role === "user";
                    const isBot = msg.role === "bot";
                    return (
                      <div
                        key={msg.id}
                        className={`flex ${isUser ? "justify-start" : "justify-end"}`}
                      >
                        <div
                          className={`max-w-[82%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed shadow-xs ${
                            isUser
                              ? "rounded-tl-sm border border-[var(--color-border)] bg-white text-[var(--color-ink)]"
                              : isBot
                              ? "rounded-tr-sm bg-[#e6f0ec] text-[var(--color-ink)]"
                              : "rounded-tr-sm bg-[var(--color-brand)] text-white"
                          }`}
                        >
                          <div
                            className={`mb-1 flex items-center gap-1.5 text-[11px] font-medium ${
                              isUser || isBot ? "text-[var(--color-ink-muted)]" : "text-white/80"
                            }`}
                          >
                            {isUser ? (
                              <>
                                <UserRound className="h-3 w-3" /> Guest
                              </>
                            ) : isBot ? (
                              <>
                                <Bot className="h-3 w-3" /> AI concierge
                              </>
                            ) : (
                              <>
                                <MessageCircle className="h-3 w-3" /> Staff
                              </>
                            )}
                          </div>
                          <div className="whitespace-pre-wrap break-words">{msg.content || "—"}</div>
                          <div
                            className={`mt-1 text-right text-[10px] tabular-nums ${
                              isUser || isBot ? "text-[var(--color-ink-muted)]" : "text-white/75"
                            }`}
                          >
                            {formatMessageTime(msg.created_at)}
                          </div>
                        </div>
                      </div>
                    );
                  })
                )}
                <div ref={messagesEndRef} />
              </div>

              {/* Error banner */}
              {sendError && (
                <div className="border-t border-[var(--color-danger-soft)] bg-[var(--color-danger-soft)] px-4 py-2 text-xs text-[var(--color-danger)]">
                  {sendError}
                </div>
              )}

              {/* Composer */}
              <form
                onSubmit={handleSend}
                className="flex items-center gap-2 border-t border-[var(--color-border)] bg-white p-3"
              >
                <input
                  type="text"
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  placeholder="Write a WhatsApp reply (turns auto-bot off for this guest)..."
                  className="flex-1 rounded-lg border border-[var(--color-border)] bg-[var(--color-canvas)] px-3.5 py-2 text-sm focus:border-[var(--color-brand)] focus:bg-white focus:outline-none"
                />
                <button
                  type="submit"
                  disabled={!draft.trim() || sendMutation.isPending}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--color-brand)] px-4 py-2 text-sm font-medium text-white transition hover:bg-[var(--color-brand-hover)] disabled:opacity-50"
                >
                  <Send className="h-4 w-4" />
                  {sendMutation.isPending ? "Sending..." : "Send"}
                </button>
              </form>
            </>
          )}
        </section>
      </div>

      <ConfirmDialog
        open={clearConfirmOpen}
        title="Clear chat history"
        message={`This permanently removes all stored messages for ${selectedContact?.wp_name || selectedNumber}.`}
        confirmLabel="Clear history"
        destructive
        loading={clearHistoryMutation.isPending}
        onClose={() => setClearConfirmOpen(false)}
        onConfirm={() => {
          if (selectedNumber) clearHistoryMutation.mutate(selectedNumber);
        }}
      />
    </div>
  );
}
