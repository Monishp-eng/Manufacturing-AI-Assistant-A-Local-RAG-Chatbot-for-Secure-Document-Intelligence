import React, { useMemo } from 'react';
import { getDocumentFileUrl } from '../api';
import { useChatStore } from '../context/chatStore';

export function CitationCard({ source, index, onFocusSource, anchorId }) {
  const { setPreviewPdf } = useChatStore();

  const previewText = useMemo(() => {
    if (!source?.excerpt) return 'No context available.';
    return source.excerpt.trim();
  }, [source]);

  if (!source) return null;

  const pageLabel = source.page !== undefined && source.page !== null ? source.page : '1';

  const handleCardClick = () => {
    // Notify the chat container if needed
    onFocusSource?.(source, index - 1);
    
    // Mount this document page to the global PDF split pane
    const fileUrl = getDocumentFileUrl(source.document_id) || source.previewUrl || '';
    const finalUrl = fileUrl ? `${fileUrl}#page=${pageLabel}` : '';
    setPreviewPdf(finalUrl, source.document, true);
  };

  return (
    <button
      id={anchorId}
      type="button"
      onClick={handleCardClick}
      className="group flex w-[210px] shrink-0 flex-col rounded-xl border border-white/5 bg-zinc-900/20 p-3.5 text-left shadow-sm transition-all duration-300 hover:scale-[1.01] hover:border-blue-500/10 hover:bg-zinc-800/25 hover:shadow-xl"
    >
      <div className="flex items-start gap-2 min-w-0">
        <span className="mt-0.5 inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-blue-500/10 text-[9px] font-semibold text-blue-400 ring-1 ring-blue-500/15">
          {index}
        </span>
        <div className="min-w-0 flex-1">
          <div className="truncate text-xs font-semibold text-zinc-200 group-hover:text-white" title={source.document}>
            {source.document || 'Document.pdf'}
          </div>
          <div className="mt-1 flex items-center gap-1.5 text-[9px] text-zinc-500">
            <span className="rounded-full bg-white/5 px-2 py-0.5">Page {pageLabel}</span>
          </div>
        </div>
      </div>

      <div className="mt-2.5 rounded-lg border border-white/5 bg-zinc-950/40 p-2.5 text-[10px] leading-relaxed text-zinc-400 transition-colors group-hover:border-blue-500/5 group-hover:bg-zinc-950/60 h-[75px] overflow-hidden relative">
        <div className="line-clamp-3 text-zinc-300 select-none">{previewText}</div>
        <div className="absolute bottom-0 inset-x-0 h-4 bg-gradient-to-t from-zinc-950/80 to-transparent pointer-events-none" />
      </div>

      <div className="mt-2.5 flex items-center justify-between text-[9px] uppercase tracking-wider text-zinc-500 font-mono font-medium leading-none">
        <span>Preview source</span>
        <span className="text-blue-400 opacity-0 group-hover:opacity-100 transition-opacity">View →</span>
      </div>
    </button>
  );
}
