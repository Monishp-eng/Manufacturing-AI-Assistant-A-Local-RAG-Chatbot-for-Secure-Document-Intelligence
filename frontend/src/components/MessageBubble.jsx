import React, { useEffect, useMemo, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import { useChatStore } from '../context/chatStore';
import remarkMath from 'remark-math';
import rehypeKatex from 'rehype-katex';
import { toApiUrl } from '../api';

function stripAssistantMetadata(content) {
  return content
    .replace(/^Source:\s.*$/gim, '')
    .replace(/^Confidence Score:\s.*$/gim, '')
    .replace(/\n{3,}/g, '\n\n')
    .trim();
}

function decorateInlineCitations(content) {
  return (content || '').replace(/\[(\d+)\]/g, '[$1](citation:$1)');
}

function tokenizeForStreaming(content) {
  return (content || '').match(/\S+\s*/g) || [''];
}

export function MessageBubble({ message, onFocusSource, onRegenerate }) {
  const isUser = message.role === 'user';
  const { setIsTtsSpeaking } = useChatStore();
  
  const content = useMemo(() => {
    if (isUser) return message.content || '';
    return stripAssistantMetadata(message.content || '');
  }, [isUser, message.content]);
  
  const shouldStream = !isUser && message.isNew && content.length > 0;
  const [displayContent, setDisplayContent] = useState(shouldStream ? '' : content);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [openPreviewIdx, setOpenPreviewIdx] = useState(null);

  useEffect(() => {
    if (!shouldStream) {
      setDisplayContent(content);
      return undefined;
    }

    const tokens = tokenizeForStreaming(content);
    let currentIndex = 0;
    let cancelled = false;
    const step = Math.max(1, Math.ceil(tokens.length / 50));
    setDisplayContent('');

    const timer = window.setInterval(() => {
      if (cancelled) return;
      currentIndex = Math.min(tokens.length, currentIndex + step);
      setDisplayContent(tokens.slice(0, currentIndex).join(''));
      if (currentIndex >= tokens.length) {
        window.clearInterval(timer);
        message.isNew = false;
      }
    }, 15);

    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [content, shouldStream]);

  const handleSpeakToggle = () => {
    if (isSpeaking) {
      window.speechSynthesis.cancel();
      setIsSpeaking(false);
      setIsTtsSpeaking(false);
    } else {
      window.speechSynthesis.cancel();
      // Strip markdown syntax for natural-sounding audio readback
      const cleanText = content.replace(/[*_`#~\[\]()]/g, ' ');
      const utterance = new SpeechSynthesisUtterance(cleanText);
      utterance.lang = 'en-US';
      utterance.onend = () => {
        setIsSpeaking(false);
        setIsTtsSpeaking(false);
      };
      utterance.onerror = () => {
        setIsSpeaking(false);
        setIsTtsSpeaking(false);
      };
      
      const voices = window.speechSynthesis.getVoices();
      const premiumVoice = voices.find(v => v.name.includes('Google') || v.name.includes('Natural') || v.name.includes('Microsoft'));
      if (premiumVoice) utterance.voice = premiumVoice;
      
      setIsSpeaking(true);
      setIsTtsSpeaking(true);
      window.speechSynthesis.speak(utterance);
    }
  };

  useEffect(() => {
    // Automatically speak once the text has finished streaming on screen
    if (!isUser && message.isNew && content.length > 0 && !shouldStream) {
      handleSpeakToggle();
    }
    return () => {
      // Only cancel if this bubble is the one currently speaking to avoid cutting off other speech
      if (isSpeaking) {
        window.speechSynthesis.cancel();
        setIsTtsSpeaking(false);
      }
    };
  }, [content, isUser, message.isNew, shouldStream, isSpeaking]);

  const citations = !isUser && Array.isArray(message.sources) ? message.sources : [];
  const markdownContent = useMemo(() => decorateInlineCitations(displayContent), [displayContent]);

  const mdComponents = useMemo(() => ({
    a: ({ href, children }) => {
      const match = /^citation:(\d+)$/.exec(href || '');
      if (!match) {
        return (
          <a 
            className="text-blue-400 hover:text-blue-300 underline underline-offset-2 transition-colors font-medium" 
            href={href} 
            target="_blank" 
            rel="noreferrer"
          >
            {children}
          </a>
        );
      }

      const citationNumber = Number(match[1]);
      return (
        <button
          type="button"
          onClick={() => onFocusSource?.(message.id, citationNumber - 1)}
          className="inline-flex items-center justify-center rounded bg-blue-500/10 px-1 py-0.5 mx-0.5 text-[10px] font-semibold text-blue-400 border border-blue-500/20 transition-all hover:bg-blue-500/20 hover:text-white"
          aria-label={`Open citation ${citationNumber}`}
        >
          [{citationNumber}]
        </button>
      );
    },
    h1: ({ node, ...props }) => <h2 className="mb-2 mt-4 text-base font-semibold text-white first:mt-0" {...props} />,
    h2: ({ node, ...props }) => <h3 className="mb-1.5 mt-3.5 text-sm font-semibold text-white first:mt-0" {...props} />,
    h3: ({ node, ...props }) => <h4 className="mb-1 mt-3 text-xs font-semibold text-blue-400 first:mt-0" {...props} />,
    p: ({ node, ...props }) => <p className="mb-3 text-[13.5px] leading-relaxed text-zinc-300 last:mb-0" {...props} />,
    ul: ({ node, ...props }) => <ul className="mb-3 list-disc space-y-1.5 pl-5 text-zinc-300" {...props} />,
    ol: ({ node, ...props }) => <ol className="mb-3 list-decimal space-y-1.5 pl-5 text-zinc-300" {...props} />,
    li: ({ node, ...props }) => <li className="text-[13.5px] leading-relaxed text-zinc-300" {...props} />,
    strong: ({ node, ...props }) => <strong className="font-semibold text-white" {...props} />,
    code: ({ node, ...props }) => (
      <code className="rounded border border-white/5 bg-zinc-900/80 px-1 py-0.5 font-mono text-[11px] text-blue-400" {...props} />
    ),
    pre: ({ node, ...props }) => (
      <pre className="custom-scrollbar my-3 overflow-x-auto rounded-xl border border-white/5 bg-zinc-950 p-4 text-[12px] font-mono text-zinc-300 shadow-inner" {...props} />
    ),
    blockquote: ({ node, ...props }) => (
      <blockquote className="my-3 rounded-xl border border-blue-500/10 bg-blue-500/5 px-4 py-3 text-[13px] leading-relaxed text-zinc-300" {...props} />
    ),
  }), [onFocusSource, message.id]);

  return (
    <div className={`flex w-full ${isUser ? 'justify-end' : 'justify-start'} animate-fade-up`}>
      <div className={`flex w-full gap-4 max-w-3xl ${isUser ? 'flex-row-reverse justify-start' : 'justify-start'}`}>
        
        {/* Avatars */}
        <div className="flex flex-col items-center gap-2">
          <div
            className={`relative flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-[9px] font-mono font-semibold shadow-sm select-none border ${
              isUser
                ? 'border-white/5 bg-zinc-900 text-zinc-300'
                : 'border-blue-500/10 bg-zinc-900 text-blue-400 shadow-[0_0_12px_rgba(59,130,246,0.15)]'
            }`}
          >
            {isUser ? 'US' : 'AI'}
            {!isUser && <span className="absolute -bottom-0.5 -right-0.5 h-2 w-2 rounded-full bg-blue-500 shadow-[0_0_8px_rgba(59,130,246,0.4)]" />}
          </div>

          {/* Speaker Button under AI Avatar */}
          {!isUser && (
            <button
              type="button"
              onClick={handleSpeakToggle}
              className={`p-1.5 rounded-lg border transition-all ${
                isSpeaking 
                  ? 'bg-blue-500/10 border-blue-500/20 text-blue-400 animate-pulse' 
                  : 'bg-zinc-900/40 border-white/5 text-zinc-500 hover:text-zinc-300 hover:bg-zinc-800'
              }`}
              title={isSpeaking ? "Mute speech" : "Read aloud"}
            >
              <svg className="h-3 w-3" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                {isSpeaking ? (
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.2} d="M15.536 8.464a5 5 0 010 7.072m2.828-9.9a9 9 0 010 12.728M5.586 15H4a1 1 0 01-1-1v-4a1 1 0 011-1h1.586l4.707-4.707C10.923 3.663 12 4.109 12 5v14c0 .891-1.077 1.337-1.707.707L5.586 15z" />
                ) : (
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.2} d="M15.536 8.464a5 5 0 010 7.072m2.828-9.9a9 9 0 010 12.728M5.586 15H4a1 1 0 01-1-1v-4a1 1 0 011-1h1.586l4.707-4.707C10.923 3.663 12 4.109 12 5v14c0 .891-1.077 1.337-1.707.707L5.586 15z" />
                )}
              </svg>
            </button>
          )}
        </div>

        {/* Message Panel */}
        <div className="min-w-0 flex-1 space-y-3">
          
          <div className="relative overflow-hidden text-sm leading-relaxed text-zinc-200">
            {isUser ? (
              <div className="bg-zinc-900/40 rounded-2xl px-4 py-3.5 border border-white/5 inline-block text-left text-zinc-100 max-w-[85%] float-right">
                <p className="whitespace-pre-wrap leading-relaxed">{content}</p>
              </div>
            ) : (
              <div className="space-y-4 px-1 py-1 text-left text-zinc-200">
                <div className="prose-custom max-w-none">
                  <ReactMarkdown
                    components={mdComponents}
                    remarkPlugins={[remarkMath]}
                    rehypePlugins={[rehypeKatex]}
                  >
                    {markdownContent}
                  </ReactMarkdown>
                  {/* Regenerate answer button */}
                  {!isUser && onRegenerate && (
                    <button
                      type="button"
                      onClick={() => onRegenerate(message.id)}
                      className="mt-1 text-xs font-medium text-blue-400 hover:text-blue-300 underline"
                      aria-label="Regenerate this answer"
                    >
                      ↺ Regenerate
                    </button>
                  )}
                </div>

                {shouldStream && displayContent !== content && (
                  <span className="inline-flex items-center gap-1">
                    <span className="inline-block h-3.5 w-0.5 animate-cursor rounded-full bg-blue-500" />
                  </span>
                )}
              </div>
            )}
          </div>

          {/* Automatically render only the single most related page-extracted diagram inline inside the assistant bubble */}
          {!isUser && Array.isArray(message.sources) && (
            (() => {
              const allImages = [];
              message.sources.forEach((src, srcIdx) => {
                if (Array.isArray(src.images)) {
                  src.images.forEach(imgUrl => {
                    if (!allImages.some(item => item.url === imgUrl)) {
                      // Calculate relevance score: earlier RAG sources get higher base score
                      let score = 100 - (srcIdx * 10);
                      const text = `${src.excerpt || ''} ${src.section_title || ''}`.toLowerCase();
                      if (text.includes('fig') || text.includes('diagram') || text.includes('shown') || text.includes('picture')) {
                        score += 50;
                      }
                      allImages.push({
                        url: imgUrl,
                        doc: src.document,
                        page: src.page,
                        score: score
                      });
                    }
                  });
                }
              });
              if (allImages.length === 0) return null;
              
              // Sort by relevance score and pick ONLY the single most related picture
              allImages.sort((a, b) => b.score - a.score);
              const bestImage = allImages[0];

              return (
                <div className="my-4">
                  <div className="rounded-xl border border-white/5 bg-zinc-950/40 p-2.5 max-w-md animate-fade-up">
                    <span className="text-[10px] font-mono text-zinc-500 mb-1.5 block">Most Relevant Diagram from {bestImage.doc} (Page {bestImage.page})</span>
                    <div className="rounded-lg overflow-hidden border border-white/5 bg-zinc-900/10 flex justify-center">
                      <img
                        src={toApiUrl(bestImage.url)}
                        alt={`Extracted diagram on page ${bestImage.page}`}
                        className="max-h-[260px] object-contain w-auto select-none rounded"
                        loading="lazy"
                      />
                    </div>
                  </div>
                </div>
              );
            })()
          )}

          {/* Citations Dock */}
          {!isUser && citations.length > 0 && (
            <div className="flex flex-wrap gap-2 pt-1.5 animate-fade-up">
              {citations.map((cit, idx) => (
                <button
                  key={idx}
                  id={`citation-${message.id}-${idx}`}
                  onClick={() => onFocusSource(message.id, idx)}
                  className="flex items-center gap-1.5 rounded-lg border border-white/5 bg-zinc-900/35 px-2.5 py-1 text-[10px] text-zinc-400 hover:border-blue-500/10 hover:bg-zinc-800/45 hover:text-white transition shadow-sm max-w-[200px]"
                >
                  <span className="shrink-0 text-[8px] font-bold text-blue-400">[{idx + 1}]</span>
                  <span className="truncate font-medium">{cit.document || 'Document.pdf'}</span>
                  <span className="shrink-0 text-zinc-500 font-mono">p.{cit.page || 1}</span>
                </button>
              ))}
            </div>
          )}

          {/* Timestamp */}
          <p className={`px-1 text-[9px] text-zinc-600 ${isUser ? 'text-right' : 'text-left'} font-mono leading-none`}>
            {message.timestamp ? new Date(message.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : ''}
          </p>
        </div>
      </div>
    </div>
  );
}
