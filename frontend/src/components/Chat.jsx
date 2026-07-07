import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useChatStore } from '../context/chatStore';
import { deleteDocument, queryDocuments, uploadDocument, getDocumentFileUrl, uploadDocumentChunked, toApiUrl } from '../api';
import { MessageBubble } from './MessageBubble';
import { VoiceRecorder } from './VoiceRecorder';

function createMessageId(prefix = 'msg') {
  if (typeof crypto !== 'undefined' && crypto.randomUUID) {
    return `${prefix}-${crypto.randomUUID()}`;
  }
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

const SUGGESTIONS = [
  {
    title: 'Explore AWS Prep Guide',
    desc: 'Summarize key requirements and exam scope.',
    prompt: 'What are the main AWS certification requirements and key topics covered in CLF-C02?',
  },
  {
    title: 'PPE Safety Procedures',
    desc: 'What safety gear is mandatory in heavy machinery zones?',
    prompt: 'Can you summarize the PPE requirements and standard safety steps for heavy machinery operators?',
  },
  {
    title: 'Emergency Protocols',
    desc: 'What is the shutdown routine during a hydraulic failure?',
    prompt: 'What are the emergency shutdown steps in case of hydraulic pressure loss or system failure?',
  },
  {
    title: 'CNC Setup Sequence',
    desc: 'Show standard startup and calibration procedures.',
    prompt: 'Walk me through the standard operating sequence and calibration steps for a CNC milling machine.',
  },
];

const THINKING_STAGES = [
  'Checking documents...',
  'Reading source contexts...',
  'Formulating answer...'
];

export function Chat({ toggleSidebar }) {
  const [input, setInput] = useState('');
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadSubStatus, setUploadSubStatus] = useState('');
  const [isRenaming, setIsRenaming] = useState(false);
  const [tempTitle, setTempTitle] = useState('');
  const [thinkingStage, setThinkingStage] = useState(0);
  const [isFocused, setIsFocused] = useState(false);
  const [isDragOver, setIsDragOver] = useState(false);
  const [localPreviewUrls, setLocalPreviewUrls] = useState({});
  const [showScrollBtn, setShowScrollBtn] = useState(false);

  const {
    sessionId,
    messages,
    addMessage,
    updateMessage,
    loading,
    setLoading,
    loadSessions,
    sessions,
    setError,
    selectSession,
    voiceModeEnabled,
    toggleVoiceMode,
    documents,
    renameSession,
    isTtsSpeaking,
    // Global PDF Preview Panel
    isPdfOpen,
    setPreviewPdf,
    togglePdf,
    createSession,
  } = useChatStore();

  const fileInputRef = useRef(null);
  const threadEndRef = useRef(null);
  const containerRef = useRef(null);
  const uploadUrlsRef = useRef(new Set());
  const abortControllerRef = useRef(null);
  const textareaRef = useRef(null);
  const uploadAbortControllerRef = useRef(null);

  useEffect(() => {
    return () => {
      if (abortControllerRef.current) {
        abortControllerRef.current.abort();
      }
      if (uploadAbortControllerRef.current) {
        uploadAbortControllerRef.current.abort();
      }
    };
  }, []);

  // ChatGPT/Claude-style auto-growing textarea height alignment
  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
      textareaRef.current.style.height = `${Math.min(textareaRef.current.scrollHeight, 160)}px`;
    }
  }, [input]);

  const activeSession = sessions.find((session) => session.session_id === sessionId);
  const activeTitle = activeSession ? activeSession.title : 'New Chat';

  const documentsWithPreview = useMemo(
    () =>
      (documents || []).map((document) => ({
        ...document,
        previewUrl: document.fileUrl || getDocumentFileUrl(document.id) || localPreviewUrls[document.name] || null,
      })),
    [documents, localPreviewUrls]
  );

  const scrollToBottom = (behavior = 'smooth') => {
    threadEndRef.current?.scrollIntoView({ behavior });
  };

  useEffect(() => {
    scrollToBottom('smooth');
  }, [messages.length, loading]);

  useEffect(() => {
    if (!loading) {
      setThinkingStage(0);
      return undefined;
    }

    setThinkingStage(0);
    const timer = window.setInterval(() => {
      setThinkingStage((stage) => (stage + 1) % THINKING_STAGES.length);
    }, 1200);

    return () => window.clearInterval(timer);
  }, [loading]);

  useEffect(() => {
    const closeMenu = () => setIsRenaming(false);
    window.addEventListener('pointerdown', closeMenu);
    return () => window.removeEventListener('pointerdown', closeMenu);
  }, []);

  useEffect(() => {
    return () => {
      uploadUrlsRef.current.forEach((url) => URL.revokeObjectURL(url));
      uploadUrlsRef.current.clear();
    };
  }, []);

  useEffect(() => {
    const handleGlobalKeyDown = (event) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'n') {
        event.preventDefault();
        createSession();
      }
    };
    window.addEventListener('keydown', handleGlobalKeyDown);
    return () => {
      window.removeEventListener('keydown', handleGlobalKeyDown);
    };
  }, [createSession]);

  const handleScroll = () => {
    if (!containerRef.current) return;
    const { scrollTop, scrollHeight, clientHeight } = containerRef.current;
    setShowScrollBtn(scrollHeight - scrollTop - clientHeight > 185);
  };

  const handleHeaderRenameSubmit = async () => {
    if (tempTitle.trim() && tempTitle.trim() !== activeTitle) {
      try {
        await renameSession(sessionId, tempTitle.trim());
      } catch (err) {
        console.error(err);
      }
    }
    setIsRenaming(false);
  };

  const handleShareChat = async () => {
    const shareText = `Document Chat: "${activeTitle}"\nConversation history with ${documents.length} PDF attachments.`;
    try {
      if (navigator.share) {
        await navigator.share({
          title: activeTitle,
          text: shareText,
        });
        return;
      }
      await navigator.clipboard.writeText(shareText);
    } catch (err) {
      console.warn('Unable to share:', err);
    }
  };

const handleFocusSource = (messageId, sourceIndex) => {
  const msg = messages.find(entry => entry.id === messageId);
  if (!msg || !Array.isArray(msg.sources)) return;
  const source = msg.sources[sourceIndex];
  if (!source) return;
  const fileUrl = getDocumentFileUrl(source.document_id) || source.previewUrl || '';
  const pageNum = source.page || 1;
  const finalUrl = fileUrl ? `${fileUrl}#page=${pageNum}` : '';
  setPreviewPdf(finalUrl, source.document, true);
};

  const openDocumentPreview = (document, page = 1) => {
    if (!document) return;
    const fileUrl = getDocumentFileUrl(document.id) || document.previewUrl || '';
    const finalUrl = fileUrl ? `${fileUrl}#page=${page}` : '';
    setPreviewPdf(finalUrl, document.name, true);
  };

  const handleDeleteDoc = async (docId, event) => {
    event.stopPropagation();
    if (window.confirm('Remove this document from the workspace?')) {
      try {
        await deleteDocument(docId);
        await selectSession(sessionId);
        await loadSessions();
      } catch (err) {
        setError(`Failed to delete document: ${err.message}`);
      }
    }
  };

  const handleCancelUpload = () => {
    if (uploadAbortControllerRef.current) {
      uploadAbortControllerRef.current.abort();
      uploadAbortControllerRef.current = null;
    }
  };

  const handleFileUpload = async (file) => {
    if (!file) return;

    if (!file.name.toLowerCase().endsWith('.pdf')) {
      setError('Please select a valid PDF document.');
      return;
    }

    const controller = new AbortController();
    uploadAbortControllerRef.current = controller;

    setUploading(true);
    setUploadProgress(0);
    setUploadSubStatus('Initializing upload...');
    setError(null);

    const previewUrl = URL.createObjectURL(file);
    uploadUrlsRef.current.add(previewUrl);
    setLocalPreviewUrls((current) => ({
      ...current,
      [file.name]: previewUrl,
    }));

    try {
      await uploadDocumentChunked(file, sessionId, setUploadProgress, setUploadSubStatus, controller.signal);
      setUploadProgress(100);
      setUploadSubStatus('Document indexed successfully!');
      
      await selectSession(sessionId);
      await loadSessions();
    } catch (err) {
      if (err.name === 'AbortError' || err.message?.includes('aborted') || controller.signal.aborted) {
        setUploadSubStatus('Upload cancelled.');
      } else {
        setError(`Failed to index document: ${err.message}`);
      }
    } finally {
      uploadAbortControllerRef.current = null;
      window.setTimeout(() => {
        setUploading(false);
        setUploadProgress(0);
        setUploadSubStatus('');
      }, 2000);
      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }
    }
  };

  const handleQuery = async (queryText) => {
    const trimmed = queryText.trim();
    if (!trimmed || loading) return;

    const controller = new AbortController();
    abortControllerRef.current = controller;

    addMessage({
      id: createMessageId('user'),
      role: 'user',
      content: trimmed,
      timestamp: new Date().toISOString(),
    });
    setInput('');
    setLoading(true);

    const assistantMessageId = createMessageId('assistant');
    
    // Add empty assistant message immediately that we will stream into
    addMessage({
      id: assistantMessageId,
      role: 'assistant',
      content: '',
      sources: [],
      timestamp: new Date().toISOString(),
      isNew: false, // Disables local post-receive simulated word typing
    });

    try {
      const response = await fetch(toApiUrl(`/session/${sessionId}/query/stream`), {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'text/event-stream',
        },
        body: JSON.stringify({ query: trimmed, top_k: 5 }),
        signal: controller.signal,
      });

      if (!response.ok) {
        throw new Error(`Streaming failed: ${response.statusText}`);
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      let accumulatedAnswer = '';

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        // Keep the last incomplete line in the buffer
        buffer = lines.pop() || '';

        for (const line of lines) {
          const trimmedLine = line.trim();
          if (!trimmedLine.startsWith('data: ')) continue;
          
          try {
            const data = JSON.parse(trimmedLine.substring(6));
            if (data.token) {
              accumulatedAnswer += data.token;
              updateMessage(assistantMessageId, { content: accumulatedAnswer });
            } else if (data.done) {
              // Final packet with sources and confidence
              if (data.sources) {
                updateMessage(assistantMessageId, { 
                  sources: data.sources,
                  confidence: data.confidence || 0.95
                });
              }
            } else if (data.error) {
              updateMessage(assistantMessageId, { content: `⚠️ Error: ${data.error}` });
            }
          } catch (e) {
            console.error('Error parsing SSE chunk:', e);
          }
        }
      }

      // Map roboting responses to helpful replies
      let cleanAnswer = accumulatedAnswer;
      if (cleanAnswer === "No relevant information found." || cleanAnswer === "I could not find this information in the uploaded documents.") {
        cleanAnswer = "I checked your uploaded documents, but couldn't find any direct mention of that topic. Could you try rephrasing or uploading another manual?";
        updateMessage(assistantMessageId, { content: cleanAnswer });
      }

      await loadSessions();
    } catch (err) {
      if (err.name === 'AbortError' || err.message?.includes('aborted') || controller.signal.aborted) {
        updateMessage(assistantMessageId, { content: '⚠️ *Request cancelled by user.*' });
      } else {
        updateMessage(assistantMessageId, { content: `I encountered an issue communicating with the document assistant: ${err.message}` });
      }
    } finally {
      setLoading(false);
      abortControllerRef.current = null;
    }
  };

  const handleRegenerate = async (assistantMessageId) => {
    const idx = messages.findIndex((msg) => msg.id === assistantMessageId);
    if (idx <= 0) return; // No preceding user message
    const userMsg = messages[idx - 1];
    if (!userMsg || userMsg.role !== 'user') return;
    await handleQuery(userMsg.content);
  };

  const handleCancelQuery = () => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
    }
    window.speechSynthesis.cancel();
    useChatStore.setState({ isTtsSpeaking: false });
  };

  const handleSubmit = (event) => {
    event.preventDefault();
    handleQuery(input);
  };

  const handleDrop = (event) => {
    event.preventDefault();
    setIsDragOver(false);
    const file = event.dataTransfer.files?.[0];
    if (file) {
      handleFileUpload(file);
    }
  };

  return (
    <div className="relative flex h-full min-h-0 flex-col overflow-hidden bg-[#08080A] text-zinc-100">
      
      {/* Top Header Bar */}
      <header className="shrink-0 glass-header px-4 h-14 flex items-center justify-between border-b border-white/5 bg-zinc-950/20">
        <div className="flex min-w-0 items-center gap-2.5">
          <button
            onClick={toggleSidebar}
            className="lg:hidden rounded-lg p-1.5 text-zinc-400 hover:bg-white/5 hover:text-white transition"
          >
            <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 6h16M4 12h16M4 18h16" />
            </svg>
          </button>

          <div className="min-w-0 flex items-center gap-1.5">
            {isRenaming ? (
              <input
                type="text"
                value={tempTitle}
                onChange={(event) => setTempTitle(event.target.value)}
                onBlur={handleHeaderRenameSubmit}
                onKeyDown={(event) => {
                  if (event.key === 'Enter') handleHeaderRenameSubmit();
                  if (event.key === 'Escape') setIsRenaming(false);
                }}
                autoFocus
                className="max-w-[200px] rounded-lg border border-white/10 bg-zinc-950 px-2.5 py-1 text-xs text-white outline-none focus:border-blue-500/30"
              />
            ) : (
              <div className="flex min-w-0 items-center gap-1">
                <h1
                  onClick={() => {
                    setTempTitle(activeTitle);
                    setIsRenaming(true);
                  }}
                  className="truncate text-xs font-semibold text-zinc-200 tracking-wide cursor-text hover:text-white transition-colors"
                >
                  {activeTitle}
                </h1>
                <button
                  onClick={() => {
                    setTempTitle(activeTitle);
                    setIsRenaming(true);
                  }}
                  className="rounded-lg p-1 text-zinc-500 hover:text-zinc-200 transition-colors"
                  title="Rename"
                >
                  <svg className="h-3 w-3" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15.232 5.232l3.536 3.536m-2.036-5.036a2.5 2.5 0 113.536 3.535L6.5 21.036H3v-3.572L16.732 3.732z" />
                  </svg>
                </button>
              </div>
            )}
          </div>
        </div>

        {/* Global Toolbar Controls */}
        <div className="flex items-center gap-1.5">
          <button
            onClick={togglePdf}
            disabled={documentsWithPreview.length === 0}
            className={`rounded-lg px-2.5 py-1.5 text-xs font-medium transition ${
              isPdfOpen
                ? 'bg-blue-500/10 border border-blue-500/20 text-blue-400'
                : 'border border-white/5 bg-zinc-900/30 text-zinc-400 hover:bg-zinc-800 hover:text-white'
            } disabled:opacity-20 disabled:cursor-not-allowed`}
            title="Split viewer pane"
          >
            Split View
          </button>

          <button
            onClick={handleShareChat}
            disabled={messages.length === 0}
            className="rounded-lg border border-white/5 bg-zinc-900/30 p-1.5 text-zinc-400 hover:bg-zinc-800 hover:text-white transition disabled:opacity-20 disabled:cursor-not-allowed"
            title="Share"
          >
            <svg className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8.684 10.742l4.636-2.318a3 3 0 10-.001-4.848L8.684 5.894a3 3 0 100 4.848zm0 0a3 3 0 010-4.848m0 4.848a3 3 0 000-4.848m0 4.848l4.636 2.318a3 3 0 10.002-4.848l-4.638-2.318z" />
            </svg>
          </button>


        </div>
      </header>

      {/* Main Conversation Stream */}
      <div className="flex min-h-0 flex-1 overflow-hidden">
        <div
          ref={containerRef}
          onScroll={handleScroll}
          onDragEnter={(event) => {
            event.preventDefault();
            setIsDragOver(true);
          }}
          onDragOver={(event) => {
            event.preventDefault();
            setIsDragOver(true);
          }}
          onDragLeave={(event) => {
            event.preventDefault();
            setIsDragOver(false);
          }}
          onDrop={handleDrop}
          className="relative min-w-0 flex-1 overflow-y-auto px-4 pb-6 pt-6 scroll-smooth scrollbar-none"
        >
          <div className="chat-container-width flex flex-col gap-6">
            
            {/* Elegant AI Greeting (Empty Screen) */}
            {messages.length === 0 ? (
              <div className="flex min-h-[56vh] flex-col items-center justify-center px-4 text-center animate-fade-up">
                
                {/* Custom Breathing Glowing Orb */}
                <div className="relative flex h-14 w-14 items-center justify-center rounded-full bg-zinc-900 border border-white/10 shadow-2xl animate-breathing-orb">
                  <svg className="h-5 w-5 text-blue-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.8} d="M19 11a7 7 0 01-7 7m0 0a7 7 0 01-7-7m7 7v4m0 0H8m4 0h4m-4-8a3 3 0 01-3-3V5a3 3 0 116 0v6a3 3 0 01-3 3z" />
                  </svg>
                </div>

                <h2 className="mt-6 text-xl font-medium tracking-tight text-white sm:text-2xl">
                  How can I help with your documents today?
                </h2>
                
                <p className="mt-2.5 max-w-md text-xs leading-relaxed text-zinc-500 font-light">
                  Upload PDF manuals, certification exam guides, or system SOPs. Ask questions and get conversational grounded answers immediately.
                </p>

                {/* Suggestions Board */}
                <div className="mt-8 grid w-full max-w-2xl gap-3 sm:grid-cols-2">
                  {SUGGESTIONS.map((suggestion) => (
                    <button
                      key={suggestion.title}
                      onClick={() => handleQuery(suggestion.prompt)}
                      className="group flex flex-col rounded-xl border border-white/5 bg-zinc-900/20 p-4 text-left transition-all duration-300 hover:scale-[1.02] hover:-translate-y-0.5 hover:border-blue-500/20 hover:bg-zinc-900/40 hover:shadow-[0_8px_30px_rgba(0,0,0,0.35),_0_0_20px_rgba(59,130,246,0.06)] active:scale-[0.99]"
                    >
                      <span className="text-xs font-semibold text-zinc-300 group-hover:text-blue-400 transition-colors">
                        {suggestion.title}
                      </span>
                      <span className="mt-1 text-[11px] leading-relaxed text-zinc-500">
                        {suggestion.desc}
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <div className="space-y-6 pb-6 pt-2">
                {messages.map((message) => (
                  <MessageBubble key={message.id} message={message} onFocusSource={handleFocusSource} onRegenerate={handleRegenerate} />
                ))}

                {/* AI Thinking State */}
                {loading && (
                  <div className="flex items-start gap-4 animate-fade-up select-none">
                    <div className="relative flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-zinc-900 border border-white/5 text-[9px] font-mono font-semibold text-blue-400">
                      AI
                      <span className="absolute -bottom-0.5 -right-0.5 h-2 w-2 rounded-full bg-blue-500 shadow-[0_0_8px_rgba(59,130,246,0.5)]" />
                    </div>
                    <div className="min-w-0 flex-1 rounded-2xl border border-white/5 bg-zinc-900/35 px-4 py-4 shadow-xl backdrop-blur-xl">
                      <div className="flex items-center gap-3 text-xs text-zinc-300">
                        <div className="flex items-center gap-1">
                          <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-blue-400" />
                          <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-blue-400" style={{ animationDelay: '150ms' }} />
                          <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-blue-400" style={{ animationDelay: '300ms' }} />
                        </div>
                        <span className="text-zinc-500 font-mono tracking-wide">{THINKING_STAGES[thinkingStage]}</span>
                      </div>
                    </div>
                  </div>
                )}

                <div ref={threadEndRef} />
              </div>
            )}
          </div>

          {/* Quick Scroll Down */}
          {showScrollBtn && (
            <button
              onClick={() => scrollToBottom('smooth')}
              className="absolute bottom-24 right-6 z-20 flex h-9 w-9 items-center justify-center rounded-full border border-white/5 bg-zinc-950/80 text-zinc-400 hover:text-white shadow-xl transition-transform hover:-translate-y-0.5"
              title="Scroll down"
            >
              <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M19 13l-7 7-7-7m14-6l-7 7-7-7" />
              </svg>
            </button>
          )}

          {/* Drag Overlay */}
          {isDragOver && (
            <div className="pointer-events-none absolute inset-4 z-30 rounded-2xl border border-dashed border-blue-500/20 bg-blue-500/[0.01] backdrop-blur-xs flex items-center justify-center">
              <div className="text-center p-6 bg-zinc-950/80 rounded-2xl border border-white/5 shadow-2xl">
                <p className="text-sm font-semibold text-white">Drop your PDF here</p>
                <p className="text-[10px] text-zinc-500 mt-1 uppercase tracking-wider">to upload & index into this chat</p>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Floating Index State */}
      {uploading && (
        <div className="px-4 mt-2 sm:px-6">
          <div className="chat-container-width rounded-xl border border-white/5 bg-zinc-900/60 px-4 py-3 text-xs text-zinc-200 backdrop-blur-xl animate-fade-in">
            <div className="flex items-center justify-between gap-4">
              <div className="flex items-center gap-2.5 min-w-0">
                <span className="h-2 w-2 rounded-full bg-blue-500 animate-pulse" />
                <span className="truncate text-zinc-400 font-light">{uploadSubStatus || "Analyzing and indexing PDF manual..."}</span>
              </div>
              <div className="flex items-center gap-3 shrink-0 select-none">
                <span className="font-mono text-zinc-500">{uploadProgress}%</span>
                {uploadProgress < 100 && uploadSubStatus !== 'Upload cancelled.' && (
                  <button
                    type="button"
                    onClick={handleCancelUpload}
                    className="rounded-xl bg-zinc-950/60 hover:bg-rose-950/50 border border-white/5 text-zinc-400 hover:text-rose-400 px-2.5 py-1 text-[10px] font-medium transition active:scale-95"
                    title="Cancel upload"
                  >
                    Cancel
                  </button>
                )}
              </div>
            </div>
            <div className="mt-2.5 h-1 overflow-hidden rounded-full bg-white/5">
              <div className="h-full rounded-full bg-blue-500 transition-all duration-300" style={{ width: `${uploadProgress}%` }} />
            </div>
          </div>
        </div>
      )}

      {/* Document Dock and Composer */}
      <div className="shrink-0 px-4 py-4 sm:px-6 sm:pb-6 relative">
        <div className="chat-container-width">
          
          {/* Active Documents Dock */}
          {documentsWithPreview.length > 0 && (
            <div className="mb-3 rounded-xl border border-white/5 bg-zinc-950/40 p-2.5 backdrop-blur-md">
              <div className="flex items-center justify-between px-1 mb-1.5">
                <span className="text-[10px] uppercase tracking-wider font-semibold text-zinc-500 font-mono">Workspace Documents ({documentsWithPreview.length})</span>
              </div>

              <div className="flex gap-2 overflow-x-auto pb-1 max-h-[85px] scrollbar-none">
                {documentsWithPreview.map((document) => (
                  <div
                    key={document.id}
                    onClick={() => openDocumentPreview(document, 1)}
                    className="relative shrink-0 flex items-center gap-2.5 rounded-lg border border-white/5 bg-zinc-900/40 px-2.5 py-1.5 text-left cursor-pointer hover:scale-[1.02] hover:-translate-y-0.5 hover:border-white/10 hover:bg-zinc-800/40 active:scale-[0.98] transition group max-w-[200px]"
                  >
                    <span className="shrink-0 text-zinc-500 group-hover:text-blue-400 transition-colors">📄</span>
                    <span className="truncate text-xs text-zinc-300 font-medium select-none pr-4">{document.name}</span>
                    
                    <button
                      type="button"
                      onClick={(e) => handleDeleteDoc(document.id, e)}
                      className="absolute right-1 text-zinc-600 hover:text-rose-400 p-0.5 opacity-0 group-hover:opacity-100 transition-opacity rounded"
                      title="Remove document"
                    >
                      <svg className="h-3 w-3" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                      </svg>
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Premium Floating Input Composer */}
          <form
            onSubmit={handleSubmit}
            className={`glass-input-container rounded-2xl px-3 py-2.5 ${
              isFocused ? 'ring-1 ring-blue-500/10' : ''
            }`}
          >
            <div className="flex items-end gap-2">
              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf"
                onChange={(event) => handleFileUpload(event.target.files?.[0])}
                className="hidden"
                disabled={uploading || loading}
              />

              {/* Attach Button (Plus Icon) */}
              <button
                type="button"
                onClick={() => !uploading && fileInputRef.current?.click()}
                disabled={uploading || loading}
                className="mb-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-zinc-800/40 border border-white/10 text-zinc-200 hover:text-white hover:bg-zinc-700/60 hover:scale-105 active:scale-95 transition disabled:scale-100 disabled:opacity-20 shadow-inner"
                title="Attach document (PDF)"
              >
                <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.2} d="M12 4v16m8-8H4" />
                </svg>
              </button>

              <div className="relative flex min-h-[40px] flex-1 items-center bg-transparent py-1.5">
                <textarea
                  ref={textareaRef}
                  rows={1}
                  value={input}
                  onChange={(event) => setInput(event.target.value)}
                  onFocus={() => setIsFocused(true)}
                  onBlur={() => setIsFocused(false)}
                  placeholder="Ask a question about your documents..."
                  disabled={loading || uploading}
                  className="min-w-0 flex-1 border-0 bg-transparent px-2.5 py-1 text-sm text-white placeholder:text-zinc-600 focus:outline-none disabled:opacity-50 resize-none h-[24px] max-h-[160px] overflow-y-auto font-sans leading-relaxed custom-scrollbar"
                  onKeyDown={(e) => {
                    if ((e.key === 'Enter' && !e.shiftKey) || (e.key === 'Enter' && (e.ctrlKey || e.metaKey))) {
                      e.preventDefault();
                      handleSubmit(e);
                    }
                  }}
                />
              </div>

              <VoiceRecorder 
                inputValue={input}
                onInputChange={setInput}
                onQuerySubmit={handleQuery}
                abortControllerRef={abortControllerRef}
              />

              {loading || isTtsSpeaking ? (
                <button
                  type="button"
                  onClick={handleCancelQuery}
                  className="mb-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-rose-600 hover:bg-rose-500 text-white shadow-lg transition animate-pulse"
                  title="Stop generating/reading"
                >
                  <svg className="h-4 w-4" fill="currentColor" viewBox="0 0 24 24">
                    <rect x="4" y="4" width="16" height="16" rx="2" />
                  </svg>
                </button>
              ) : (
                <button
                  type="submit"
                  disabled={uploading || !input.trim()}
                  className="mb-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-blue-600 hover:bg-blue-500 hover:scale-105 active:scale-95 text-white shadow-lg transition-all duration-200 disabled:scale-100 disabled:opacity-50 disabled:cursor-not-allowed"
                  title="Send query"
                >
                  <svg className="h-5 w-5 transform rotate-90" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.2} d="M12 19l9 2-9-18-9 18 9-2zm0 0v-8" />
                  </svg>
                </button>
              )}
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}
