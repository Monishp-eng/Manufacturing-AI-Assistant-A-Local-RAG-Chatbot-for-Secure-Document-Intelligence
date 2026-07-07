import React, { useEffect, useState } from 'react';
import { healthCheck } from './api';
import { Sidebar } from './components/Sidebar';
import { Chat } from './components/Chat';
import { PDFViewer } from './components/PDFViewer';
import { ErrorBoundary } from './components/ErrorBoundary';
import { useChatStore } from './context/chatStore';
import './index.css';

const storageKey = 'manufacturing-rag-session-id';

function App() {
  const { 
    initializeSession, 
    setError, 
    error, 
    loadSessions, 
    createSession,
    isPdfOpen,
    previewPdfUrl,
    previewPdfName,
    closePdf
  } = useChatStore();
  
  const [connected, setConnected] = useState(false);
  const [loading, setLoading] = useState(true);
  const [sidebarOpen, setSidebarOpen] = useState(false);

  // States for resizable PDF split-pane
  const [pdfWidth, setPdfWidth] = useState(() => {
    const saved = localStorage.getItem('manufacturing-rag-pdf-width');
    return saved ? Number(saved) : Math.round(window.innerWidth * 0.45);
  });
  const [isResizing, setIsResizing] = useState(false);

  const startResizing = (e) => {
    e.preventDefault();
    setIsResizing(true);
  };

  useEffect(() => {
    if (!isResizing) return;

    const handleMouseMove = (e) => {
      // Calculate new width from the right edge
      const newWidth = window.innerWidth - e.clientX;
      const minWidth = 320; // minimum width in pixels
      const maxWidth = window.innerWidth * 0.85; // maximum 85% of screen width

      if (newWidth >= minWidth && newWidth <= maxWidth) {
        setPdfWidth(newWidth);
        localStorage.setItem('manufacturing-rag-pdf-width', String(newWidth));
      }
    };

    const handleMouseUp = () => {
      setIsResizing(false);
    };

    window.addEventListener('mousemove', handleMouseMove);
    window.addEventListener('mouseup', handleMouseUp);
    return () => {
      window.removeEventListener('mousemove', handleMouseMove);
      window.removeEventListener('mouseup', handleMouseUp);
    };
  }, [isResizing]);

  // Adjust PDF width if window resizes to prevent overflows
  useEffect(() => {
    const handleResize = () => {
      if (pdfWidth > window.innerWidth * 0.85) {
        setPdfWidth(Math.round(window.innerWidth * 0.45));
      }
    };
    window.addEventListener('resize', handleResize);
    return () => window.removeEventListener('resize', handleResize);
  }, [pdfWidth]);

  useEffect(() => {
    let cancelled = false;

    async function boot() {
      try {
        await healthCheck();
        if (cancelled) return;
        setConnected(true);

        await loadSessions();

        let activeSession = localStorage.getItem(storageKey);
        const currentSessions = useChatStore.getState().sessions;
        const sessionExists = currentSessions.some(s => s.session_id === activeSession);

        if (!activeSession || !sessionExists) {
          if (currentSessions.length > 0) {
            activeSession = currentSessions[0].session_id;
          } else {
            activeSession = await createSession();
          }
        }
        await initializeSession(activeSession);
      } catch (bootError) {
        if (!cancelled) {
          setConnected(false);
          setError(
            bootError instanceof Error
              ? bootError.message
              : 'Unable to reach the document gateway. Ensure the local AI engine is running.'
          );
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    boot();
    return () => {
      cancelled = true;
    };
  }, []);

  const toggleSidebar = () => {
    setSidebarOpen(!sidebarOpen);
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-[#08080A] text-zinc-100 flex items-center justify-center px-6 relative overflow-hidden">
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_top,_rgba(59,130,246,0.06),_transparent_40%),radial-gradient(circle_at_bottom_right,_rgba(6,182,212,0.06),_transparent_35%)]" />

        <div className="relative rounded-2xl border border-white/5 bg-zinc-900/60 backdrop-blur-xl px-12 py-10 shadow-2xl text-center max-w-sm space-y-6">
          <div className="h-10 w-10 rounded-full border-2 border-zinc-700 border-t-blue-500 animate-spin mx-auto" role="status" aria-label="Loading" />
          <div>
            <h3 className="text-sm font-medium text-white tracking-wide">Initializing workspace</h3>
            <p className="text-[10px] text-zinc-500 mt-2 uppercase tracking-[0.25em] font-semibold">Conversational AI Assistant</p>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className={`h-screen w-screen bg-[#08080A] text-zinc-100 flex overflow-hidden relative ${isResizing ? 'select-none' : ''}`}>
      
      <Sidebar
        isOpen={sidebarOpen}
        toggleSidebar={toggleSidebar}
        connected={connected}
      />

      <main className="flex-1 flex h-full overflow-hidden transition-all duration-300 lg:pl-64">
        {/* Main Conversation canvas */}
        <div className="flex-1 flex flex-col h-full overflow-hidden relative">
          <Chat toggleSidebar={toggleSidebar} />
        </div>

        {/* Resizable Split Divider */}
        {isPdfOpen && (
          <div
            onMouseDown={startResizing}
            className={`hidden md:block w-1.5 cursor-col-resize hover:bg-blue-500/40 active:bg-blue-500/60 transition-colors z-40 shrink-0 h-full relative ${
              isResizing ? 'bg-blue-500/50' : 'bg-white/5'
            }`}
            title="Drag to resize PDF preview panel"
          >
            {/* Visual indicator bar in middle */}
            <div className="absolute inset-y-1/2 left-[2px] w-[2px] h-8 bg-zinc-600 rounded -translate-y-1/2" />
          </div>
        )}

        {/* Right PDF Split Screen Panel */}
        <div
          style={{
            width: isPdfOpen 
              ? (window.innerWidth < 768 ? '100%' : `${pdfWidth}px`) 
              : '0px',
            transition: isResizing 
              ? 'none' 
              : 'width 0.4s cubic-bezier(0.16, 1, 0.3, 1), opacity 0.4s cubic-bezier(0.16, 1, 0.3, 1)'
          }}
          className={`h-full border-l border-white/5 bg-[#0C0C0E] overflow-hidden flex flex-col shrink-0 max-w-full ${
            isPdfOpen 
              ? 'fixed md:static inset-y-0 right-0 z-30 md:z-auto opacity-100' 
              : 'opacity-0 pointer-events-none'
          }`}
        >
          <div className="h-14 border-b border-white/5 px-4 flex items-center justify-between bg-zinc-950/20">
            <div className="flex items-center gap-2 overflow-hidden">
              <span className="text-xs font-semibold text-zinc-400 select-none uppercase tracking-wider shrink-0">Preview</span>
              <span className="text-zinc-600 font-light shrink-0">/</span>
              <span className="text-xs font-medium text-zinc-200 truncate max-w-[280px]">
                {previewPdfName || 'Document Preview'}
              </span>
            </div>
            <button
              onClick={closePdf}
              className="p-1.5 rounded-lg text-zinc-500 hover:text-white hover:bg-white/5 transition"
              title="Close Panel"
            >
              <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
              </svg>
            </button>
          </div>
          
          <div className="flex-1 bg-[#101012] relative flex flex-col overflow-hidden h-full">
            {previewPdfUrl ? (
              (() => {
                let cleanUrl = previewPdfUrl;
                let pageAnchor = 1;
                const hashIndex = previewPdfUrl.indexOf('#page=');
                if (hashIndex !== -1) {
                  cleanUrl = previewPdfUrl.substring(0, hashIndex);
                  pageAnchor = Number(previewPdfUrl.substring(hashIndex + 6)) || 1;
                }
                return (
                  <ErrorBoundary>
                    <PDFViewer
                      pdfUrl={cleanUrl}
                      initialPage={pageAnchor}
                    />
                  </ErrorBoundary>
                );
              })()
            ) : (
              <div className="absolute inset-0 flex flex-col items-center justify-center text-zinc-600 gap-3 p-6 text-center">
                <svg className="h-8 w-8 text-zinc-700 animate-pulse" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                </svg>
                <p className="text-xs max-w-xs leading-relaxed text-zinc-500">Select an inline citation reference in the chat stream to display this document page side-by-side.</p>
              </div>
            )}
          </div>
        </div>
      </main>

      {error && (
        <div className="fixed bottom-6 right-6 z-50 max-w-sm rounded-2xl border border-rose-500/10 bg-rose-950/80 backdrop-blur-xl p-4 text-xs text-rose-100 shadow-2xl animate-fade-up" role="alert">
          <div className="flex items-start gap-3">
            <span className="h-5 w-5 rounded-lg bg-rose-500/10 flex items-center justify-center text-rose-400 shrink-0 font-bold">
              !
            </span>
            <div className="flex-1">
              <h4 className="font-semibold text-white">System Error</h4>
              <p className="mt-1 leading-relaxed text-slate-300">{error}</p>
            </div>
            <button
              onClick={() => setError(null)}
              className="p-1 rounded text-slate-400 hover:text-white transition shrink-0"
            >
              <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M6 18L18 6M6 6l12 12" />
              </svg>
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

export default App;
