/**
 * ChatPanel — Painel de chat com o Agente Hermes
 * Cockpit ONS-SIN
 * Usa SSE streaming para respostas em tempo real
 */

import { useState, useRef, useCallback, useEffect } from 'react';
import { Send, Bot, User, X, Loader2, Copy, RotateCcw } from 'lucide-react';
import { api } from '../../services/api';
import { cn } from '../../design-system/utils';
import { useSlideIn } from '../../design-system/hooks';
import type { ChatMessage, ChatContext } from '../../types';

interface ChatPanelProps {
  context: ChatContext;
  embedded?: boolean;
  onClose?: () => void;
}

export function ChatPanel({ context, embedded = false, onClose }: ChatPanelProps) {
  const { close } = useSlideIn();
  const handleClose = onClose ?? close;
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      role: 'assistant',
      content:
        'Olá! Sou o assistente operacional HERMES. O banco está integrado com 431k+ observações horárias, 146k+ previsões probabilísticas P10/P50/P90, 13.4k eventos de rampa OpSDA, 13 cenários curados NZB 2050 e despacho nacional 7 zonas com reserva dinâmica conformal (Q = 3,00027).',
      timestamp: new Date().toISOString(),
    },
  ]);
  const [input, setInput] = useState('');
  const [isStreaming, setIsStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const messagesContainerRef = useRef<HTMLDivElement>(null);
  const abortControllerRef = useRef<AbortController | null>(null);

  const scrollToBottom = useCallback(() => {
    const el = messagesContainerRef.current;
    if (el) {
      el.scrollTo({
        top: el.scrollHeight,
        behavior: 'smooth',
      });
    }
  }, []);

  useEffect(() => {
    scrollToBottom();
  }, [messages, scrollToBottom]);

  useEffect(() => () => abortControllerRef.current?.abort(), []);

  const copyToClipboard = async (text: string) => {
    await navigator.clipboard.writeText(text);
  };

  const sendMessage = async () => {
    if (!input.trim() || isStreaming) return;

    const userMessage: ChatMessage = {
      role: 'user',
      content: input.trim(),
      timestamp: new Date().toISOString(),
    };

    setMessages((prev) => [...prev, userMessage]);
    setError(null);
    setIsStreaming(true);

    setInput('');

    abortControllerRef.current = new AbortController();

    const assistantMessageId = Date.now().toString();

    try {
      const response = await api.chat.stream(
        [...messages, userMessage],
        context as Record<string, unknown>,
        abortControllerRef.current.signal
      );

      // Handle SSE frames incrementally; network chunks can split an event anywhere.
      const reader = response.body?.getReader();
      if (!reader) throw new Error('A resposta do Hermes não contém um stream.');
      const decoder = new TextDecoder();
      let assistantContent = '';
      let buffer = '';

      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: '',
          timestamp: new Date().toISOString(),
          metadata: { id: assistantMessageId },
        },
      ]);

      const consumeFrame = (frame: string) => {
        const payload = frame
          .split(/\r?\n/)
          .filter((line) => line.startsWith('data:'))
          .map((line) => line.slice(5).trimStart())
          .join('\n');
        if (!payload) return;

        const eventData = JSON.parse(payload) as {
          content?: string;
          done?: boolean;
          metadata?: Record<string, unknown>;
        };
        if (eventData.content) {
          assistantContent += eventData.content;
          const cleanDisplay = assistantContent
            .replace(/<think>[\s\S]*?<\/think>/g, '')
            .replace(/<think>[\s\S]*/g, '⏳ Consultando banco de dados ONS e modelos probabilísticos...')
            .trim();
          setMessages((prev) =>
            prev.map((msg) =>
              msg.metadata?.id === assistantMessageId
                ? { ...msg, content: cleanDisplay || '⏳ Processando resposta técnica...' }
                : msg
            )
          );
        }
        if (eventData.done) {
          setMessages((prev) =>
            prev.map((msg) =>
              msg.metadata?.id === assistantMessageId
                ? { ...msg, metadata: { ...msg.metadata, ...eventData.metadata } }
                : msg
            )
          );
        }
      };

      while (true) {
        const { done, value } = await reader.read();
        buffer += done ? decoder.decode() : decoder.decode(value, { stream: true });
        const frames = buffer.split(/\r?\n\r?\n/);
        buffer = frames.pop() ?? '';
        frames.forEach(consumeFrame);
        if (done) break;
      }
      if (buffer.trim()) consumeFrame(buffer);
    } catch (err) {
      const aborted = err instanceof Error && err.name === 'AbortError';
      if (!aborted) setError(err instanceof Error ? err.message : 'Erro ao enviar mensagem');
      setMessages((prev) => prev.filter((msg) => msg.metadata?.id !== assistantMessageId));
    } finally {
      setIsStreaming(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  };

  const clearChat = () => {
    abortControllerRef.current?.abort();
    setIsStreaming(false);
    setError(null);
    setMessages([
      {
        role: 'assistant',
        content:
          'Olá! Sou o assistente operacional HERMES. O banco está integrado com 431k+ observações horárias, 146k+ previsões probabilísticas P10/P50/P90, 13.4k eventos de rampa OpSDA, 13 cenários curados NZB 2050 e despacho nacional 7 zonas com reserva dinâmica conformal (Q = 3,00027).',
        timestamp: new Date().toISOString(),
      },
    ]);
  };

  const formatTime = (iso: string) => {
    try {
      return new Date(iso).toLocaleTimeString('pt-BR', {
        hour: '2-digit',
        minute: '2-digit',
        hour12: false,
        timeZone: 'America/Sao_Paulo',
      });
    } catch {
      return '';
    }
  };

  return (
    <div className="flex flex-col flex-1 min-h-0 h-full overflow-hidden bg-[var(--color-bg-primary)]">
      {/* Header fixo no topo do chat */}
      <div className="flex items-center justify-between px-3 py-2.5 border-b border-[var(--color-border)] bg-[var(--color-bg-secondary)] shrink-0 z-10">
        <div className="flex items-center gap-2 min-w-0">
          <div className="w-8 h-8 rounded-lg bg-[var(--color-semantic-info)]/10 border border-[var(--color-semantic-info)]/30 flex items-center justify-center shrink-0">
            <Bot size={16} className="text-[var(--color-semantic-info)]" />
          </div>
          <div className="min-w-0">
            <h3 className="text-sm font-semibold text-[var(--color-text-primary)] truncate">
              Chat com Hermes
            </h3>
            <p className="text-[10px] text-[var(--color-text-muted)] truncate">
              Subsistema: {context.subsystem || 'ALL'} • Horizonte: {context.horizon || '1h'}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-1 shrink-0">
          <button
            onClick={clearChat}
            className="flex items-center gap-1 px-2 py-1 rounded hover:bg-[var(--color-bg-hover)] text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] text-xs transition-colors-fast"
            aria-label="Limpar chat"
            title="Reiniciar conversa"
            disabled={messages.length <= 1}
          >
            <RotateCcw size={13} />
            <span className="hidden sm:inline text-[11px]">Limpar</span>
          </button>
          {(!embedded || onClose) && (
            <button
              onClick={handleClose}
              className="flex items-center gap-1 px-2 py-1 rounded bg-[var(--color-bg-card)] border border-[var(--color-border)] hover:bg-[var(--color-bg-hover)] text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] text-xs transition-colors-fast"
              aria-label="Fechar chat"
              title="Fechar chat"
            >
              <X size={14} />
              <span className="hidden sm:inline text-[11px]">Fechar</span>
            </button>
          )}
        </div>
      </div>

      {/* Messages Container — scroll isolado, nunca desloca o Header */}
      <div
        ref={messagesContainerRef}
        className="flex-1 min-h-0 overflow-y-auto p-3 space-y-4"
        role="log"
        aria-live="polite"
      >
        {messages.map((msg, idx) => (
          <div
            key={`${msg.metadata?.id || idx}-${msg.timestamp}`}
            className={cn(
              'flex gap-3',
              msg.role === 'user' ? 'flex-row-reverse' : 'flex-row'
            )}
          >
            <div
              className={cn(
                'w-7 h-7 rounded-full flex items-center justify-center shrink-0',
                msg.role === 'user'
                  ? 'bg-[var(--color-semantic-info)]/20 text-[var(--color-semantic-info)]'
                  : 'bg-[var(--color-semantic-nominal)]/20 text-[var(--color-semantic-nominal)]'
              )}
            >
              {msg.role === 'user' ? <User size={14} /> : <Bot size={14} />}
            </div>
            <div
              className={cn(
                'max-w-[85%] px-3.5 py-2.5 rounded-xl text-sm leading-relaxed overflow-x-auto',
                msg.role === 'user'
                  ? 'bg-[var(--color-semantic-info)]/10 text-[var(--color-text-primary)] rounded-tr-none border border-[var(--color-semantic-info)]/20'
                  : 'bg-[var(--color-bg-card)] text-[var(--color-text-primary)] rounded-tl-none border border-[var(--color-border)]'
              )}
            >
              <div className="whitespace-pre-wrap break-words font-mono text-xs leading-relaxed">
                {msg.content}
              </div>
              <div className="flex items-center justify-end gap-1 mt-1.5">
                <span className="text-[10px] text-[var(--color-text-muted)]">
                  {formatTime(msg.timestamp || '')}
                </span>
                {msg.role === 'assistant' && (
                  <button
                    onClick={() => copyToClipboard(msg.content)}
                    className="p-1 rounded hover:bg-[var(--color-bg-hover)] text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)] transition-colors-fast"
                    aria-label="Copiar resposta"
                    title="Copiar resposta"
                  >
                    <Copy size={11} />
                  </button>
                )}
              </div>
            </div>
          </div>
        ))}
      </div>

      {/* Typing indicator */}
      {isStreaming && (
        <div className="flex gap-3 px-3 pb-2 shrink-0 animate-pulse">
          <div className="w-7 h-7 rounded-full bg-[var(--color-semantic-nominal)]/20 flex items-center justify-center shrink-0">
            <Bot size={14} className="text-[var(--color-semantic-nominal)]" />
          </div>
          <div className="px-3 py-2 bg-[var(--color-bg-card)] rounded-xl rounded-tl-none border border-[var(--color-border)]">
            <div className="flex gap-1">
              <span
                className="w-2 h-2 rounded-full bg-[var(--color-text-muted)] animate-bounce"
                style={{ animationDelay: '0ms' }}
              />
              <span
                className="w-2 h-2 rounded-full bg-[var(--color-text-muted)] animate-bounce"
                style={{ animationDelay: '150ms' }}
              />
              <span
                className="w-2 h-2 rounded-full bg-[var(--color-text-muted)] animate-bounce"
                style={{ animationDelay: '300ms' }}
              />
            </div>
          </div>
        </div>
      )}

      {/* Error */}
      {error && (
        <div className="px-3 pb-2 text-center shrink-0">
          <span className="px-2 py-1 text-[10px] font-medium bg-[var(--color-semantic-critical)]/20 text-[var(--color-semantic-critical)] rounded border border-[var(--color-semantic-critical)]/30">
            {error}
          </span>
        </div>
      )}

      {/* Input fixo no rodapé */}
      <div className="p-3 border-t border-[var(--color-border)] bg-[var(--color-bg-secondary)] shrink-0">
        <div className="flex gap-2">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Digite sua pergunta... (Enter para enviar, Shift+Enter para nova linha)"
            disabled={isStreaming}
            rows={1}
            className={cn(
              'flex-1 px-3 py-2 bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg text-sm text-[var(--color-text-primary)] placeholder-[var(--color-text-muted)]',
              'focus:border-[var(--color-focus)] focus:outline-none focus:ring-1 focus:ring-[var(--color-focus)]',
              'resize-none transition-colors-fast',
              isStreaming && 'opacity-50 cursor-not-allowed'
            )}
            style={{ minHeight: '40px', maxHeight: '120px' }}
            aria-label="Mensagem para o Hermes"
          />
          <button
            onClick={sendMessage}
            disabled={!input.trim() || isStreaming}
            className={cn(
              'p-2.5 rounded-lg flex items-center justify-center shrink-0',
              'transition-colors-fast',
              !input.trim() || isStreaming
                ? 'bg-[var(--color-bg-card)] text-[var(--color-text-muted)] cursor-not-allowed border border-[var(--color-border)]'
                : 'bg-[var(--color-semantic-info)] text-slate-950 font-semibold hover:bg-[var(--color-semantic-info)]/90'
            )}
            aria-label="Enviar mensagem"
          >
            {isStreaming ? <Loader2 size={18} className="animate-spin" /> : <Send size={18} />}
          </button>
        </div>
        <p className="text-[10px] text-[var(--color-text-muted)] text-center mt-1">
          Dica: pergunte sobre cenários NZB 2050, reserva conformal, rampas, fluxo 7 zonas ou despacho BESS
        </p>
      </div>
    </div>
  );
}
